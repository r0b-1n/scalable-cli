"""Rule-based stand-ins for the four strategy playbooks.

The real agent is a language model reading a playbook. It cannot be replayed over thousands
of days, and on real history it would know how things turned out. These policies apply each
playbook's screen and kill criteria mechanically, so they test the rules, not the model's
judgement. Screening uses the same criteria and metrics as `screen_universe`.

A policy is a strategy id plus parameters; variants differ only in parameters.
"""

from __future__ import annotations

import json
import random
from collections.abc import Iterable, Iterator
from pathlib import Path
from statistics import fmean, median
from typing import Any

from sc_research.research import SCREEN

from .backtest import View

TEMPLATES = Path(__file__).resolve().parent.parent / "strategies"
BAD_NEWS = ("warning", "dividend_cut")

# Parameters that mirror the shipped playbooks. `every` is the schedule in trading days.
BASELINE: dict[str, dict[str, Any]] = {
    "momentum-trend": {"every": 5, "max_buys": 2, "rank": "return_pct", "entry_rank_pct": 20, "exit_rank_pct": 60, "regime": "trend", "market_exit": False, "stop_pct": None, "exit_below_200d_pct": None, "max_correlation": None},
    "momentum-defensive": {"every": 5, "max_buys": 2, "rank": "return_pct", "entry_rank_pct": 20, "exit_rank_pct": 60, "regime": "msci_world", "market_exit": True, "stop_pct": None, "exit_below_200d_pct": None, "max_correlation": None},
    "quality-value": {"every": 5, "max_buys": 1, "max_debt_years": 4, "pe_base": 12, "pe_per_growth_pct": 1.5},
    "dividend": {"every": 5, "max_buys": 1, "min_yield_pct": 2.5, "max_yield_pct": 7.0, "max_payout_of_fcf": 0.7, "max_payout_of_earnings": 0.6, "min_growth": 0.95, "max_correlation": 0.4},
    "news-event": {"every": 1, "max_buys": 1, "stop_pct": 8, "max_hold_days": 20, "min_sentiment": 0.5, "kinds": ("earnings",), "confirmed_only": True, "gap_pct": 5, "regime": "calm"},
}
# Shared optional parameters and their neutral values.
NEUTRAL = {
    "rank": "return_pct",  # metric behind entry_rank_pct and exit_rank_pct
    "cooldown_days": 0,  # no rebuy this long after a sale
    "regime": None,  # buy only while: "trend" the index is above its 200-day average; "calm" and not in a sell-off; "breadth" half the universe is above its own; a benchmark's name: that one instead of the index
    "trail_pct": None,  # sell this far below the highest close since the purchase
    "max_volatility_pct": None,
    "min_return_1m_pct": None,
    "max_move_pct": None,  # news-event: skip if the price already moved this much on the news
    "min_vs_sma_200d_pct": None,  # buy only this far above the 200-day average
    "exit_rank_max_gain_pct": None,  # the rank exit sells only positions that gained less than this: winners are kept
    "skip_top_pct": None,  # ... but not among the very best this many percent: the one-off rockets
    "entry_rank_pct": None,  # buy only among the best this many percent of the universe by the ranking metric
    "exit_rank_pct": None,  # sell once a position is no longer among them
    "max_hold_days": None,  # sell after this many trading days
    "take_profit_pct": None,  # sell this far above the purchase price
    "market_exit": False,  # sell everything once the market filter (`regime`) fails
    "max_correlation": None,  # skip a security whose daily returns of the last six months correlate more than this with a position
    "target_volatility_pct": None,  # order size shrinks in proportion when a security's 1-year volatility is above this
    "draw": None,  # with rank "random": a number gives another draw of the same control
    "pick": None,  # a number: among the securities that pass, buy in a random order seeded with it (the agent's own choice among leaders)
    "exit_every": 1,  # review positions only on every n-th run: buy often, sell rarely
    "brake_drawdown_pct": None,  # sell everything once the strategy's account is this far below its high ...
    "brake_pause_runs": 8,  # ... and buy nothing for this many runs; the high is then counted afresh
    "market_exit_after_runs": 1,  # ... in this many reviews in a row: a market that dips for days does not count
    "market_exit_band_pct": 0,  # ... by this much: the index this far below its 200-day average
}


def score(p: dict[str, Any], isin: str, day: int, m: dict[str, float]) -> float:
    """The ranking value, higher is better. `rank` names a metric, "-metric" prefers low values,
    "random" is a control that reshuffles every 21 days."""
    rank = p["rank"]
    if rank == "random":
        return random.Random(f"{isin}:{day // 21}" if p["draw"] is None else f"{p['draw']}:{isin}:{day // 21}").random()
    return -m[rank[1:]] if rank.startswith("-") else m[rank]


class Policy:
    def __init__(self, strategy: str, **params: Any) -> None:
        template = json.loads((TEMPLATES / f"{strategy}.json").read_text(encoding="utf-8"))
        self.strategy = strategy
        self.budget: float = template["budget_eur"]
        self.p = {**NEUTRAL, "criteria": template["criteria"], **BASELINE[strategy], **params}
        self.every: int = self.p["every"]
        self.max_buys: int = self.p["max_buys"]
        self._entries, self._exit = RULES[strategy]
        self._ranks: tuple[int, dict[str, float]] = (-1, {})
        self._runs = 0
        self._weak_reviews = 0
        self._high = 0.0
        self._pause = 0

    def _rank_pct(self, v: View, isin: str) -> float:
        """Where a security stands by the ranking metric: 0 is the best of the universe, 100 the worst."""
        if self._ranks[0] != v.day:
            order = sorted(((score(self.p, i, v.day, m), i) for i in v.world.securities if (m := v.m(i))), reverse=True)
            self._ranks = (v.day, {i: n / len(order) * 100 for n, (_, i) in enumerate(order)})
        return self._ranks[1].get(isin, 100.0)

    def entries(self, v: View) -> Iterable[str]:
        """Securities to buy, best first."""
        p = self.p
        if self._pause > 0:
            self._pause -= 1
            return []
        if p["regime"] and not _market_ok(v, p["regime"]):
            return []
        scored = []
        for isin in v.world.securities:
            if isin in v.positions or v.day - v.closed.get(isin, -(10**9)) < p["cooldown_days"]:
                continue
            m = v.m(isin)
            if not m or not all(SCREEN[key](m, value) for key, value in p["criteria"].items()):
                continue
            if p["max_volatility_pct"] is not None and m["volatility_annualized_pct"] > p["max_volatility_pct"]:
                continue
            if p["min_return_1m_pct"] is not None and m["return_1m_pct"] < p["min_return_1m_pct"]:
                continue
            if p["min_vs_sma_200d_pct"] is not None and m["vs_sma_200d_pct"] < p["min_vs_sma_200d_pct"]:
                continue
            if p["entry_rank_pct"] is not None and self._rank_pct(v, isin) >= p["entry_rank_pct"]:
                continue
            if p["skip_top_pct"] is not None and self._rank_pct(v, isin) < p["skip_top_pct"]:
                continue
            score = self._entries(v, p, isin, m)
            if score is not None:
                scored.append((score if p["pick"] is None else random.Random(f"{p['pick']}:{isin}:{v.day}").random(), isin))
        ranked = [isin for _, isin in sorted(scored, reverse=True)]
        if p["max_correlation"] is None:
            return ranked
        return self._uncorrelated(v, ranked)

    def _uncorrelated(self, v: View, ranked: list[str]) -> Iterator[str]:
        """Best first, each one checked against the positions and the better ones before it.

        Lazy: the replay stops asking after the buys of the day, and most of the list is never checked.
        """
        chosen: list[str] = []
        for isin in ranked:
            if all(_correlation(v, isin, other) <= self.p["max_correlation"] for other in (*v.positions, *chosen)):
                chosen.append(isin)
                yield isin

    def size(self, v: View, isin: str) -> float:
        """Share of the order limit to spend on `isin`: 1, or less for a security more volatile than the target."""
        target, m = self.p["target_volatility_pct"], v.m(isin)
        if target is None or not m or m["volatility_annualized_pct"] <= target:
            return 1.0
        return target / m["volatility_annualized_pct"]

    def exits(self, v: View) -> list[tuple[str, str]]:
        """(isin, reason) for every position with a kill criterion."""
        out, p = [], self.p
        self._runs += 1
        if (self._runs - 1) % p["exit_every"]:
            return out
        self._high = max(self._high, v.equity)
        if p["brake_drawdown_pct"] is not None and v.positions and v.equity <= self._high * (1 - p["brake_drawdown_pct"] / 100):
            self._high, self._pause = v.equity, p["brake_pause_runs"]
            return [(isin, "loss brake") for isin in v.positions]
        weak = bool(p["market_exit"] and p["regime"] and not _market_ok(v, p["regime"], p["market_exit_band_pct"]))
        self._weak_reviews = self._weak_reviews + 1 if weak else 0
        flee = self._weak_reviews >= p["market_exit_after_runs"]
        for isin, pos in v.positions.items():
            m = v.m(isin)
            price = v.world.securities[isin].closes[v.day]
            reason = self._exit(v, self.p, pos, m, price)
            if not reason and flee:
                reason = "market below its 200-day average"
            if not reason and p["max_hold_days"] is not None and v.day - pos.day >= p["max_hold_days"]:
                reason = f"{p['max_hold_days']} days passed"
            if not reason and p["take_profit_pct"] is not None and price >= pos.price * (1 + p["take_profit_pct"] / 100):
                reason = "profit target"
            if not reason and self.p["trail_pct"] is not None and price <= pos.peak * (1 - self.p["trail_pct"] / 100):
                reason = "trailing stop"
            keep = p["exit_rank_max_gain_pct"] is not None and price >= pos.price * (1 + p["exit_rank_max_gain_pct"] / 100)
            if not reason and not keep and self.p["exit_rank_pct"] is not None and self._rank_pct(v, isin) >= self.p["exit_rank_pct"]:
                reason = "no longer among the leaders"
            if reason:
                out.append((isin, reason))
        return out


def _correlation(v: View, a: str, b: str, days: int = 126) -> float:
    """Correlation of the daily returns of two securities over the last `days`; 0 without enough history."""
    xs, ys = v.world.securities[a].closes[v.day - days : v.day + 1], v.world.securities[b].closes[v.day - days : v.day + 1]
    if len(xs) <= days or not all(xs) or not all(ys):
        return 0.0
    ra, rb = [q / p - 1 for p, q in zip(xs, xs[1:])], [q / p - 1 for p, q in zip(ys, ys[1:])]
    ma, mb = fmean(ra), fmean(rb)
    spread = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / spread if spread else 0.0


def _market_ok(v: View, mode: str, band: float = 0) -> bool:
    if mode == "winter":  # "sell in May": in the market from November to April only
        return v.world.days[v.day].month in (11, 12, 1, 2, 3, 4)
    if mode == "breadth":  # what the agent reads from screen_universe: half the universe above its 200-day average
        above = [m["vs_sma_200d_pct"] > 0 for i in v.world.securities if (m := v.m(i))]
        return bool(above) and sum(above) / len(above) * 100 >= 50 - band
    if mode == "distance":  # the universe's average distance from the 200-day average, also in screen_universe
        gaps = [m["vs_sma_200d_pct"] for i in v.world.securities if (m := v.m(i))]
        return bool(gaps) and fmean(gaps) > -band
    series = v.world.benchmarks.get(mode) or []  # a benchmark by name: an ETF the agent can look up
    recent = [x for x in series[max(0, v.day - 199) : v.day + 1] if x]
    if len(recent) == 200:
        return (recent[-1] / fmean(recent) - 1) * 100 > -band
    r = v.lens.regime(v.day)  # also for a benchmark without 200 days of history, and in synthetic worlds
    if r["vs_sma_200d_pct"] <= -band:
        return False
    return mode != "calm" or (r["return_1m_pct"] > -6 and r["volatility_1m_pct"] < 30)


def _bad_news(v: View, isin: str, since: int) -> bool:
    """A confirmed profit warning, dividend cut or clear earnings miss after `since`."""
    return any(e.confirmed and (e.kind in BAD_NEWS or (e.kind == "earnings" and e.sentiment <= -0.5)) for e in v.lens.events(isin, since, v.day))


def _fundamentals(v: View, isin: str, price: float) -> dict[str, float] | None:
    f = v.world.facts_at(isin, v.day)
    if not f:
        return None
    shares, fcf = f["shares_outstanding_m"], f["free_cash_flow_ttm"]
    return {
        **f,
        "pe": price / f["eps_ttm"] if f["eps_ttm"] > 0 else float("inf"),
        "fcf_yield_pct": fcf / (price * shares) * 100,
        "debt_years": f["net_debt"] / fcf if fcf > 0 else float("inf"),
        "fcf_per_share": fcf / shares,
        "dividend_yield_pct": f["dividend_per_share"] / price * 100,
    }


# ---------------------------------------------------------- momentum-trend


def _momentum_entry(v: View, p: dict[str, Any], isin: str, m: dict[str, float]) -> float | None:
    # "Prefer trends backed by news or results over unexplained spikes."
    recent = v.lens.events(isin, v.day - 63, v.day)
    if any(not e.confirmed for e in recent if e.day > v.day - 15):
        return None
    backed = any(e.confirmed and e.sentiment >= 0.3 for e in recent)
    return score(p, isin, v.day, m) + (10 if backed and p["rank"] == "return_pct" else 0)


def _momentum_exit(v: View, p: dict[str, Any], pos: Any, m: dict[str, float] | None, price: float) -> str | None:
    if p["stop_pct"] is not None and price <= pos.price * (1 - p["stop_pct"] / 100):
        return f"{p['stop_pct']}% below purchase"
    if p["exit_below_200d_pct"] is not None and m and m["vs_sma_200d_pct"] < -p["exit_below_200d_pct"]:
        return "below 200-day average"
    if _bad_news(v, pos.isin, pos.day - 1):
        return "driver reversed"
    return None


# ----------------------------------------------------------- quality-value


def _sector_margin(v: View, sector: str) -> float:
    margins = [f["operating_margin_pct"] for s in v.world.securities.values() if s.sector == sector and (f := v.world.facts_at(s.isin, v.day)) and f["operating_margin_pct"] is not None]
    return median(margins)


def _quality_entry(v: View, p: dict[str, Any], isin: str, m: dict[str, float]) -> float | None:
    f = _fundamentals(v, isin, m["last"])
    if not f or f.get("financial"):  # the playbook skips securities without fundamentals; margins and cash flow of banks do not compare
        return None
    edge = f["operating_margin_pct"] - _sector_margin(v, v.world.securities[isin].sector)
    solid = f["revenue_growth_yoy_pct"] > 0 and edge > 0 and f["free_cash_flow_ttm"] > 0 and f["debt_years"] < p["max_debt_years"]
    fair = f["pe"] <= p["pe_base"] + p["pe_per_growth_pct"] * f["revenue_growth_yoy_pct"]
    return f["fcf_yield_pct"] + 0.3 * edge if solid and fair else None


def _quality_exit(v: View, p: dict[str, Any], pos: Any, m: dict[str, float] | None, price: float) -> str | None:
    f = _fundamentals(v, pos.isin, price)
    if f and not f.get("financial") and (f["free_cash_flow_ttm"] <= 0 or f["debt_years"] > 2 * p["max_debt_years"]):
        return "broken balance sheet"
    if f and f["quarters_of_shrinking_revenue"] >= 2:
        return "two quarters of shrinking revenue"
    if any(e.kind == "warning" for e in v.lens.events(pos.isin, pos.day - 1, v.day)):
        return "profit warning"
    return None


# ---------------------------------------------------------------- dividend


def _paid(v: View, isin: str, day: int) -> tuple[float, float]:
    """Dividends per share over the last year and the year before, from payments (real histories).

    The recent window is 45 days longer than a year, so a payment that comes a few weeks
    later than last year's does not look like a cut.
    """
    return v.lens.dividends(isin, day - 285, day), v.lens.dividends(isin, day - 545, day - 285)  # trading days


def _dividend_entry(v: View, p: dict[str, Any], isin: str, m: dict[str, float]) -> float | None:
    f = _fundamentals(v, isin, m["last"])
    if f and f.get("financial"):  # banks and insurers: cover by earnings, and debt is their business
        covered = 0 < f["dividend_per_share"] <= p["max_payout_of_earnings"] * f["eps_ttm"]
        stable = f["revenue_growth_yoy_pct"] >= 0
        y = f["dividend_yield_pct"]
    elif f:
        covered = 0 < f["dividend_per_share"] <= p["max_payout_of_fcf"] * f["fcf_per_share"]
        stable = f["revenue_growth_yoy_pct"] >= 0 and f["debt_years"] < 5
        y = f["dividend_yield_pct"]
    else:  # price behaviour and payment history only: the playbook's low-confidence case
        recent, before = _paid(v, isin, v.day)
        covered, stable = True, before > 0 and recent >= p["min_growth"] * before  # payments against the year before
        y = v.lens.dividends(isin, v.day - 252, v.day) / m["last"] * 100
    return y if covered and stable and p["min_yield_pct"] <= y <= p["max_yield_pct"] else None


def _dividend_exit(v: View, p: dict[str, Any], pos: Any, m: dict[str, float] | None, price: float) -> str | None:
    if any(e.kind == "dividend_cut" for e in v.lens.events(pos.isin, pos.day - 1, v.day)):
        return "dividend cut"
    f = _fundamentals(v, pos.isin, price)
    if f and f.get("financial"):
        return "earnings below dividends" if f["dividend_per_share"] > f["eps_ttm"] else None
    if f:
        return "free cash flow below dividends" if f["dividend_per_share"] > f["fcf_per_share"] else None
    recent, before = _paid(v, pos.isin, v.day)
    return "dividend cut" if recent < 0.7 * before else None


# -------------------------------------------------------------- news-event


def _news_entry(v: View, p: dict[str, Any], isin: str, m: dict[str, float]) -> float | None:
    closes = v.world.securities[isin].closes
    move = (closes[v.day] / closes[v.day - 1] - 1) * 100
    if p["max_move_pct"] is not None and move > p["max_move_pct"]:
        return None
    if v.world.real:  # no news archive: a jump against the market stands in for "material news"
        market = (v.lens.index[v.day] / v.lens.index[v.day - 1] - 1) * 100
        return move - market if p["gap_pct"] <= move - market < 20 else None
    news = [e for e in v.lens.events(isin, v.day - 1, v.day) if e.kind in p["kinds"] and e.sentiment >= p["min_sentiment"] and (e.confirmed or not p["confirmed_only"])]
    return max(e.sentiment for e in news) if news else None


def _news_exit(v: View, p: dict[str, Any], pos: Any, m: dict[str, float] | None, price: float) -> str | None:
    if price <= pos.price * (1 - p["stop_pct"] / 100):
        return f"{p['stop_pct']}% below purchase"
    if _bad_news(v, pos.isin, pos.day - 1):
        return "event reversed"
    return None  # the holding period is the shared `max_hold_days`


RULES = {
    "momentum-trend": (_momentum_entry, _momentum_exit),
    "momentum-defensive": (_momentum_entry, _momentum_exit),
    "quality-value": (_quality_entry, _quality_exit),
    "dividend": (_dividend_entry, _dividend_exit),
    "news-event": (_news_entry, _news_exit),
}

# Named parameter sets. "v5" is the shipped playbooks. A trailing "c" lets budget and limits
# grow with the account, "r" the budget only (see `run`). Earlier playbooks are kept so the
# comparisons in LAB.md can be repeated: "v1" and "v2" with stops and exits around the 200-day
# average, "v3" the rank rotation before leaders that move together were left out, "v4" with
# that rule in the momentum playbooks too (v5 keeps it for dividend only).
_V3 = {"momentum-trend": {"max_correlation": None}, "momentum-defensive": {"max_correlation": None}, "dividend": {"max_correlation": None}}
_V4 = {"momentum-trend": {"max_correlation": 0.4}, "momentum-defensive": {"max_correlation": 0.4}}
_NO_RANKS = {"max_correlation": None, "entry_rank_pct": None, "exit_rank_pct": None, "stop_pct": 15}
VARIANTS: dict[str, dict[str, Any]] = {
    "v1": {
        "momentum-trend": {
            **_NO_RANKS,
            "every": 1,
            "regime": None,
            "exit_below_200d_pct": 0,
            "criteria": {"min_return_1y_pct": 15, "above_sma_50d": True, "above_sma_200d": True, "max_rsi": 75, "max_below_high_pct": 12},
        },
        "news-event": {"regime": None},
    },
    "v2": {
        "momentum-trend": {
            **_NO_RANKS,
            "max_buys": 1,
            "exit_below_200d_pct": 3,
            "cooldown_days": 20,
            "criteria": {"min_return_1y_pct": 15, "above_sma_50d": True, "min_above_sma_200d_pct": 3, "max_rsi": 75, "max_below_high_pct": 12},
        },
    },
    "v3": _V3,
    "v3c": {"compound": True, **_V3},
    "v3r": {"compound": "budget", **_V3},
    "v4": _V4,
    "v4c": {"compound": True, **_V4},
    "v4r": {"compound": "budget", **_V4},
    "v5": {},
    "v5c": {"compound": True},
    "v5r": {"compound": "budget"},  # reinvest_profits: the budget grows, the order limits do not
}
