"""Replay a policy over a window of a world, under the executor's limits.

Timing: a run on day t sees data up to the close of t-1 and its orders fill at the close of
t. Buys fill the same day (an `auto` strategy); sells wait `sell_delay` further trading days
for the owner, because sells are always manual. One position per security, whole shares.
"""

from __future__ import annotations

import bisect
import datetime as dt
import math
from dataclasses import dataclass, replace
from statistics import fmean, median, pstdev
from typing import Any

from sc_research import metrics

from .world import Event, World

LIMITS = {"max_order_eur": 250.0, "max_day_eur": 500.0, "max_week_eur": 1500.0, "max_orders_per_day": 2}  # strategies.DEFAULT_LIMITS
FEE = 0.99  # EUR per order


class Lens:
    """Point-in-time view of a world: everything it returns for `day` uses data up to that day's close."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.times = [dt.datetime.combine(d, dt.time(), dt.UTC) for d in world.days]
        self._snapshots: dict[tuple[str, int], dict[str, float] | None] = {}
        self.by_isin: dict[str | None, list[Event]] = {}
        for event in world.events:
            self.by_isin.setdefault(event.isin, []).append(event)
        # Equal-weight index with dividends, rebalanced daily, over everything listed on both days.
        self.index = [1.0]
        members = [(s.closes, s.dividends) for s in world.securities.values()]
        for i in range(1, len(world.days)):
            moves = [(c[i] + d.get(i, 0.0)) / c[i - 1] for c, d in members if c[i - 1] and c[i]]
            self.index.append(self.index[-1] * (fmean(moves) if moves else 1.0))

    def snapshot(self, isin: str, day: int) -> dict[str, float] | None:
        """The 1-year metrics `screen_universe` filters on, plus shorter returns. None without a full year of closes."""
        key = (isin, day)
        if key not in self._snapshots:
            self._snapshots[key] = self._snapshot(self.world.securities[isin].closes, day)
        return self._snapshots[key]

    def _snapshot(self, closes: list[float | None], day: int) -> dict[str, float] | None:
        first = bisect.bisect_left(self.world.days, self.world.days[day] - dt.timedelta(days=365))
        if day - first < 200 or not closes[first]:
            return None
        points = [(self.times[i], closes[i]) for i in range(first, day + 1)]
        prices = [p for _, p in points]
        last = prices[-1]
        out = {
            "last": last,
            "return_pct": (last / prices[0] - 1) * 100,
            "return_6m_pct": (last / prices[-127] - 1) * 100,
            "return_1m_pct": (last / prices[-22] - 1) * 100,
            "return_3m_pct": (last / prices[-64] - 1) * 100,
            "return_12_1_pct": (prices[-22] / prices[0] - 1) * 100,  # the year without its last month
            "below_high_pct": (last / max(prices) - 1) * 100,
            "volatility_annualized_pct": metrics.realised_volatility(points),
            "max_drawdown_1y_pct": metrics.max_drawdown(points)["pct"],
            "rsi_14_samples": metrics.rsi(prices),
        }
        for days in (20, 50, 200):
            out[f"vs_sma_{days}d_pct"] = (last / metrics.sma_days(points, days) - 1) * 100
        out["return_blend_pct"] = (out["return_12_1_pct"] + out["return_6m_pct"] + out["return_3m_pct"]) / 3
        out["return_per_risk"] = out["return_pct"] / max(1.0, out["volatility_annualized_pct"])
        return out

    def subset(self, isins: list[str]) -> Lens:
        """The same history with fewer securities. Shares the metrics cache; the index is the subset's."""
        lens = Lens(replace(self.world, securities={i: self.world.securities[i] for i in isins}))
        lens._snapshots = self._snapshots
        return lens

    def regime(self, day: int) -> dict[str, float]:
        """State of the market index: against its 200-day average, 1-month return, recent volatility, drawdown."""
        ix = self.index[max(0, day - 252) : day + 1]
        recent = ix[-21:]
        vol = math.sqrt(sum(math.log(b / a) ** 2 for a, b in zip(recent, recent[1:])) / max(1, len(recent) - 1) * 252) * 100
        return {
            "vs_sma_200d_pct": (ix[-1] / fmean(ix[-200:]) - 1) * 100,
            "vs_sma_50d_pct": (ix[-1] / fmean(ix[-50:]) - 1) * 100,
            "return_1m_pct": (ix[-1] / ix[-min(22, len(ix))] - 1) * 100,
            "volatility_1m_pct": vol,
            "below_high_pct": (ix[-1] / max(ix) - 1) * 100,
        }

    def events(self, isin: str | None, after: int, until: int) -> list[Event]:
        """Events of a security (None: market-wide) with after < day <= until."""
        return [e for e in self.by_isin.get(isin, []) if after < e.day <= until]

    def dividends(self, isin: str, after: int, until: int) -> float:
        return sum(amount for day, amount in self.world.securities[isin].dividends.items() if after < day <= until)


def _by_year(world: World, start: int, values: list[float]) -> dict[str, float]:
    """Return per calendar year of a value series whose first entry is the day before `start`."""
    out, opened = {}, values[0]
    for i, value in enumerate(values[1:]):
        if i + 2 == len(values) or world.days[start + i + 1].year != world.days[start + i].year:
            out[str(world.days[start + i].year)] = round((value / opened - 1) * 100, 2)
            opened = value
    return out


@dataclass
class Position:
    isin: str
    shares: int
    price: float  # fill price
    day: int  # fill day
    peak: float  # highest close since the fill


@dataclass
class View:
    """What a policy sees on one run."""

    lens: Lens
    day: int  # last day with a close
    positions: dict[str, Position]
    closed: dict[str, int]  # isin -> day it was last sold
    selling: set[str]  # sells waiting for the owner
    equity: float = 0.0  # value of the strategy's account at the last close

    @property
    def world(self) -> World:
        return self.lens.world

    def m(self, isin: str) -> dict[str, float] | None:
        """Metrics of a security, or None while it cannot be judged: too little history, or not yet in its index."""
        sec = self.world.securities[isin]
        if self.day < sec.member_from or (sec.member_until is not None and self.day >= sec.member_until):
            return None
        return self.lens.snapshot(isin, self.day)


def run(
    lens: Lens, policy: Any, start: int, end: int, *, budget: float, sell_delay: int = 1, limits: dict[str, float] | None = None, fee: float = FEE, park: str | None = None, compound: bool | str = False, slippage_pct: float = 0.0
) -> dict[str, Any]:  # fmt: skip
    """Replay `policy` from day `start` to `end` (inclusive) and report how it did against the equal-weight index.

    `park` names a benchmark ("index" or one of the world's) that uninvested cash sits in,
    moved in and out for free: an upper bound on what an ETF as the resting place would add.
    `compound` lets budget and limits grow with the account. As shipped they are fixed euro
    amounts, so over years the profits pile up as cash. `compound="budget"` grows the budget
    only and keeps the order limits: what the strategy setting `reinvest_profits` does.
    `slippage_pct` is paid on every fill: buys above the close, sells below it (half the spread
    plus whatever the price moves between decision and fill).
    """
    world, limits = lens.world, {**LIMITS, **(limits or {})}
    parking = lens.index if park == "index" else world.benchmarks[park] if park else None
    cash, positions, closed = budget, {}, {}
    pending: dict[str, tuple[int, str]] = {}  # isin -> (day the sell fills, reason)
    spend: dict[int, float] = {}
    orders: dict[int, int] = {}
    equity, exposure, trades, reasons = [], [], [], {}
    fees = dividends = 0.0
    buys = 0

    slip = slippage_pct / 100

    def close(isin: str, day: int) -> float:
        return world.securities[isin].closes[day]

    for t in range(start, end + 1):
        if parking and parking[t - 1] and parking[t]:
            cash *= parking[t] / parking[t - 1]
        for isin, pos in positions.items():  # before the sells: who sells at today's close held the share on its ex-date
            paid = pos.shares * world.securities[isin].dividends.get(t, 0.0)
            cash, dividends = cash + paid, dividends + paid
            pos.peak = max(pos.peak, close(isin, t))
        for isin, (due, reason) in list(pending.items()):
            if due <= t:
                pos = positions.pop(isin)
                del pending[isin]
                sold = close(isin, t) * (1 - slip)
                cash += pos.shares * sold - fee
                fees += fee
                closed[isin] = t
                trades.append({"pnl": pos.shares * (sold - pos.price) - 2 * fee, "cost": pos.shares * pos.price, "days": t - pos.day})
                reasons[reason] = reasons.get(reason, 0) + 1

        if (t - start) % policy.every == 0 and t > 0:
            view = View(lens, t - 1, positions, closed, set(pending), equity[-1] if equity else budget)
            for isin, reason in policy.exits(view):
                if isin in positions and isin not in pending:
                    pending[isin] = (t + sell_delay, reason)
            bought = 0
            for isin in policy.entries(view):
                if bought >= policy.max_buys or orders.get(t, 0) >= limits["max_orders_per_day"]:
                    break
                if isin in positions:
                    continue
                price = close(isin, t) * (1 + slip)
                invested = sum(p.shares * p.price for p in positions.values())
                scale = equity[-1] / budget if compound is True and equity else 1.0
                room = min(
                    limits["max_order_eur"] * scale * (policy.size(view, isin) if hasattr(policy, "size") else 1.0),
                    cash if compound else budget - invested,
                    cash - fee,
                    limits["max_day_eur"] * scale - spend.get(t, 0.0),
                    limits["max_week_eur"] * scale - sum(spend.get(d, 0.0) for d in range(t - 4, t + 1)),
                )
                shares = int(room // price)
                if shares < 1:
                    continue
                cash -= shares * price + fee
                fees += fee
                spend[t] = spend.get(t, 0.0) + shares * price
                orders[t] = orders.get(t, 0) + 1
                positions[isin] = Position(isin, shares, price, t, price)
                bought, buys = bought + 1, buys + 1

        held = sum(p.shares * close(i, t) for i, p in positions.items())
        equity.append(cash + held)
        exposure.append(held / (cash + held))

    for isin, pos in positions.items():  # still open: marked at what a sale at the last close would bring before its fee
        trades.append({"pnl": pos.shares * (close(isin, end) * (1 - slip) - pos.price) - fee, "cost": pos.shares * pos.price, "days": end - pos.day, "open": True})
    equity[-1] -= slip * sum(p.shares * close(i, end) for i, p in positions.items())
    bench = [lens.index[i] / lens.index[start - 1] for i in range(start, end + 1)]
    ret, bench_ret, expo = (equity[-1] / budget - 1) * 100, (bench[-1] - 1) * 100, fmean(exposure) * 100
    invested_days = sum(t["cost"] * max(1, t["days"]) for t in trades)
    held_instead = {}
    for name, series in world.benchmarks.items():  # buy and hold with the whole budget from the first day
        if series[start - 1] and series[end]:
            values = [series[i] / series[start - 1] for i in range(start - 1, end + 1)]
            held_instead[f"{name}_pct"] = round((values[-1] - 1) * 100, 2)
            held_instead[f"{name}_drawdown_pct"] = round(_drawdown(values), 2)
            held_instead[f"{name}_yearly_pct"] = _by_year(world, start, series[start - 1 : end + 1])
    yearly, index_yearly = _by_year(world, start, [budget, *equity]), _by_year(world, start, [lens.index[start - 1], *lens.index[start : end + 1]])
    daily = [b / a - 1 for a, b in zip([budget, *equity], equity)]
    spread = pstdev(daily) if len(daily) > 1 else 0.0
    return {
        **held_instead,
        "return_pct": round(ret, 2),
        "cagr_pct": round(((equity[-1] / budget) ** (252 / len(equity)) - 1) * 100, 2) if equity[-1] > 0 else -100.0,
        "sharpe": round(fmean(daily) / spread * math.sqrt(252), 2) if spread else 0.0,  # no risk-free rate
        "max_drawdown_pct": round(_drawdown([budget, *equity]), 2),
        "benchmark_pct": round(bench_ret, 2),
        "benchmark_drawdown_pct": round(_drawdown([1.0, *bench]), 2),
        "exposure_pct": round(expo, 1),
        # What picking and timing added over holding the index with the same average exposure.
        "edge_pct": round(ret - expo / 100 * bench_ret, 2),
        # Profit per euro-year actually invested: comparable across phases of different length and exposure.
        "return_on_invested_pa_pct": round(sum(t["pnl"] for t in trades) / invested_days * 252 * 100, 1) if invested_days else None,
        "buys": buys,
        "sells": len(trades) - len(positions),
        "open": len(positions),
        "win_rate_pct": round(sum(t["pnl"] > 0 for t in trades) / len(trades) * 100) if trades else None,
        "median_hold_days": median(t["days"] for t in trades) if trades else None,
        "fees_eur": round(fees, 2),
        "dividends_eur": round(dividends, 2),
        "exits": dict(sorted(reasons.items())),
        "days": end - start + 1,
        "yearly_pct": yearly,
        "benchmark_yearly_pct": index_yearly,
    }


def _drawdown(values: list[float]) -> float:
    peak, worst = values[0], 0.0
    for v in values:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return worst * 100
