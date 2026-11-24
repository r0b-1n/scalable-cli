"""A world is what a strategy can see and trade: trading days, closes, dividends, and, in
synthetic worlds, point-in-time fundamentals and news events.

Synthetic worlds are a seeded factor model. They encode assumptions (momentum persists in
trends and reverses in ranges, quality holds up in bear markets, earnings surprises drift),
so results on them test how the rules behave under those assumptions, not whether the
assumptions hold in real markets.
"""

from __future__ import annotations

import bisect
import datetime as dt
import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SECTORS = ("Technology", "Healthcare", "Financials", "Industrials", "Consumer", "Energy", "Utilities", "Telecom")
# sector: (beta, growth, dividend yield, idiosyncratic volatility)
SECTOR_TRAITS = {
    "Technology": (1.25, 0.14, 0.006, 0.30),
    "Healthcare": (0.80, 0.08, 0.018, 0.22),
    "Financials": (1.15, 0.05, 0.038, 0.22),
    "Industrials": (1.05, 0.06, 0.022, 0.21),
    "Consumer": (0.90, 0.06, 0.024, 0.20),
    "Energy": (1.00, 0.03, 0.045, 0.26),
    "Utilities": (0.55, 0.02, 0.048, 0.15),
    "Telecom": (0.65, 0.01, 0.052, 0.17),
}
NAMES = (
    "Arvento", "Belmora", "Castellan", "Dorvik", "Elantra", "Feronia", "Galvex", "Halcyon", "Ibera", "Jorvane", "Kestrel", "Lumenor",
    "Mavrik", "Nordane", "Ostara", "Pellion", "Quorra", "Ravelin", "Solvane", "Tarsis", "Umbrix", "Valdris", "Wexford", "Xanthe",
    "Yvelon", "Zephyra", "Altamir", "Brenthal", "Corvane", "Delmont", "Estrava", "Fjordan", "Grenwick", "Helvara", "Istria", "Junova",
    "Kalmar", "Lorient", "Meridia", "Novark", "Orsino", "Praxen", "Quillon", "Rosmere", "Sandrel", "Tolvane", "Ulmar", "Vesper",
)  # fmt: skip
SUFFIX = {"Technology": "Systems", "Healthcare": "Pharma", "Financials": "Bank", "Industrials": "Industries", "Consumer": "Brands", "Energy": "Energy", "Utilities": "Utilities", "Telecom": "Telecom"}
TREND = 0.15  # annual spread of company-specific trends; sets how well past returns predict future ones
WARMUP = 560  # trading days of ordinary market before a scenario starts: enough for 200-day and 1-year metrics
LAST_DAY = dt.date(2025, 12, 31)  # fixed: metrics look back by the calendar, so results would move with the run date


@dataclass
class Security:
    isin: str
    name: str
    sector: str
    currency: str = "EUR"
    closes: list[float | None] = field(default_factory=list)  # aligned to World.days; None before listing
    dividends: dict[int, float] = field(default_factory=dict)  # day index -> cash per share
    facts: list[tuple[int, dict[str, Any]]] = field(default_factory=list)  # fundamentals as published on that day
    traits: dict[str, float] = field(default_factory=dict)
    member_from: int = 0  # day index from which a rule may see it: the day it joined its index, where that is known
    member_until: int | None = None  # ... and the day it left: it can still be held and sold, no longer bought


@dataclass
class Event:
    day: int
    kind: str  # earnings | warning | dividend_cut | takeover | hype | rating | macro
    isin: str | None  # None: market-wide
    sentiment: float  # -1..1
    headline: str
    confirmed: bool = True  # False: a single unverified source


@dataclass
class World:
    name: str
    days: list[dt.date]
    securities: dict[str, Security]
    events: list[Event] = field(default_factory=list)
    start: int = 0  # first day of the phase under test; earlier days are history only
    real: bool = False
    benchmarks: dict[str, list[float | None]] = field(default_factory=dict)  # name -> value per day, None before it starts

    def facts_at(self, isin: str, day: int) -> dict[str, Any] | None:
        """Latest fundamentals published on or before `day`."""
        latest = None
        for published, facts in self.securities[isin].facts:
            if published > day:
                break
            latest = facts
        return latest

    def benchmark(self, start: int, end: int) -> list[float]:
        """Equal-weight buy-and-hold of everything listed at `start`, as a value series from 1.0."""
        members = [s for s in self.securities.values() if s.closes[start]]
        return [sum(s.closes[i] / s.closes[start] for s in members) / len(members) for i in range(start, end + 1)]


# ------------------------------------------------------------- synthetic


def seg(days: int, ret: float, vol: float, **kw: Any) -> dict[str, Any]:
    """A regime: `ret` is the market's total return over `days`, `vol` its annual volatility.

    Optional: quality/value/growth (annual premium of the best over the worst security),
    mom (how strongly company-specific trends persist), rev (how strongly the last months'
    company-specific move is taken back: winners fall, losers rebound), corr (share of
    idiosyncratic risk that remains, <1 in panics), sectors {name: annual drift}, events
    (multiplier for warnings and dividend cuts), earn (bias of earnings surprises), jump
    (size multiplier of event moves).
    """
    return {"days": days, "ret": ret, "vol": vol, "quality": 0.03, "value": 0.02, "growth": 0.0, "mom": 1.0, "rev": 0.0, "corr": 1.0, "sectors": {}, "events": 1.0, "earn": 0.0, "jump": 1.0, **kw}


NORMAL = seg(WARMUP, 0.20, 0.14)
SCENARIOS: dict[str, tuple[str, list[dict[str, Any]]]] = {
    "bull": ("Steady bull market, low volatility", [seg(500, 0.50, 0.12, mom=1.3, growth=0.08, earn=0.2)]),
    "bear": ("Grinding bear market", [seg(380, -0.38, 0.25, quality=0.14, growth=-0.08, events=3.0, earn=-0.5, corr=0.8), seg(120, 0.06, 0.20)]),
    "crash_v": (
        "Sudden crash and V-shaped recovery",
        [seg(150, 0.10, 0.12), seg(25, -0.34, 0.60, corr=0.35, events=2.0), seg(90, 0.40, 0.35, corr=0.6, mom=0.2, rev=1.5), seg(235, 0.15, 0.16)],
    ),
    "sideways": ("Range-bound, trends keep reversing", [seg(500, 0.0, 0.16, mom=0.2, rev=2.0)]),
    "bubble_burst": (
        "Growth melt-up, then the bubble bursts",
        [
            seg(250, 0.60, 0.20, growth=0.55, value=-0.20, mom=1.6, earn=0.3),
            seg(60, -0.30, 0.42, growth=-1.30, value=0.25, corr=0.6, mom=0.2, rev=1.5),
            seg(190, -0.20, 0.28, growth=-0.50, value=0.20, quality=0.15, events=2.5, earn=-0.4),
        ],
    ),
    "rate_shock": (
        "Inflation and rate shock: growth and bond proxies fall, energy and value rise",
        [
            seg(120, 0.05, 0.14),
            seg(260, -0.20, 0.24, growth=-0.35, value=0.22, sectors={"Energy": 0.40, "Financials": 0.10, "Utilities": -0.22, "Telecom": -0.15, "Technology": -0.20}, events=1.5),
            seg(120, 0.08, 0.16),
        ],
    ),
    "geo_shock": (
        "Geopolitical shock: overnight gap, weeks of turbulence, partial recovery",
        [seg(200, 0.12, 0.13), seg(1, -0.09, 0.90, corr=0.3), seg(40, -0.06, 0.40, corr=0.5, sectors={"Energy": 0.60}), seg(120, 0.14, 0.22, mom=0.5, rev=0.5), seg(139, 0.06, 0.15)],
    ),
    "rotation": (
        "Flat index, leadership rotates between sectors every quarter",
        [
            seg(63, 0.012, 0.14, sectors={s: (0.45 if (i + k) % 2 else -0.45) for i, s in enumerate(SECTORS)}, mom=0.5, rev=0.5)
            for k in range(8)
        ],
    ),
    "earnings_storm": ("Quiet index, violent company-specific moves on results", [seg(500, 0.06, 0.14, jump=2.2, events=1.8, corr=1.3)]),
    "stagflation": (
        "Two years of a slowly falling market: growth derates, energy and value hold, results disappoint",
        [seg(500, -0.14, 0.20, growth=-0.25, value=0.15, sectors={"Energy": 0.30, "Utilities": 0.05, "Technology": -0.15}, events=1.5, earn=-0.2)],
    ),
    "melt_up": (
        "A melt-up led by momentum and growth, then a year of drifting",
        [seg(300, 0.70, 0.18, mom=1.8, growth=0.30, earn=0.3), seg(200, 0.06, 0.20, mom=0.6, rev=0.5)],
    ),
    "flash_crash": (
        "Three days of panic, recovered within weeks",
        [seg(250, 0.12, 0.12), seg(3, -0.18, 1.20, corr=0.3), seg(17, 0.19, 0.50, corr=0.5, rev=1.0), seg(230, 0.08, 0.14)],
    ),
    "sector_collapse": (
        "A flat index while one sector collapses and another takes its place",
        [seg(150, 0.05, 0.13), seg(120, 0.0, 0.18, sectors={"Financials": -0.90, "Technology": 0.30}, events=1.5), seg(230, 0.08, 0.15)],
    ),
    "l_shaped": (
        "A sharp fall that is not recovered: two years of going nowhere afterwards",
        [seg(60, -0.30, 0.50, corr=0.4, events=2.0), seg(440, 0.04, 0.18, mom=0.6, rev=0.8, earn=-0.1)],
    ),
}


def _isin(n: int) -> str:
    """Fictional ISIN: country code ZZ is unassigned; valid check digit."""
    body = f"ZZ{n:09d}"
    digits = "".join(str(int(c, 36)) for c in body)
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if i % 2 == 0 else 1)
        total += d // 10 + d % 10
    return f"{body}{(10 - total % 10) % 10}"


def business_days(count: int, end: dt.date) -> list[dt.date]:
    out, day = [], end
    while len(out) < count:
        if day.weekday() < 5:
            out.append(day)
        day -= dt.timedelta(days=1)
    return out[::-1]


def synthetic(scenario: str, seed: int = 1, *, end: dt.date = LAST_DAY) -> World:
    title, segments = SCENARIOS[scenario]
    rng = random.Random(f"{scenario}:{seed}")
    regimes = [NORMAL] * WARMUP + [s for s in segments for _ in range(s["days"])]
    n = len(regimes)
    world = World(f"{scenario}#{seed}", business_days(n, end), {}, start=WARMUP)
    ev = world.events

    # Market path: each regime's noise is centred, so the regime delivers exactly its return.
    market = []
    for r in [NORMAL, *segments]:
        noise = [rng.gauss(0, r["vol"] / math.sqrt(252)) for _ in range(r["days"])]
        centre = sum(noise) / len(noise)
        market += [math.log1p(r["ret"]) / r["days"] + x - centre for x in noise]
    sector_noise = {s: [rng.gauss(0, 0.07 / math.sqrt(252)) for _ in range(n)] for s in SECTORS}
    for i, r in enumerate(regimes):
        if i >= WARMUP and regimes[i - 1] is not r and (r["ret"] / r["days"] < -0.002 or r["vol"] >= 0.4):
            ev.append(Event(i, "macro", None, -0.8, f"Markets sell off sharply as {title.lower()} takes hold"))

    for k, base in enumerate(NAMES):
        sector = SECTORS[k % len(SECTORS)]
        beta0, growth0, yield0, idio0 = SECTOR_TRAITS[sector]
        q, v = rng.random(), rng.random()  # quality, cheapness
        g = min(1.0, max(0.0, growth0 * 4 + rng.gauss(0.1, 0.2)))  # growth tilt 0..1
        beta = max(0.3, beta0 + rng.gauss(0, 0.15) - 0.2 * (q - 0.5))
        idio = idio0 * (1.25 - 0.5 * q) * rng.uniform(0.85, 1.2)
        sec = Security(_isin(k + 1), f"{base} {SUFFIX[sector]}", sector, traits={"quality": q, "value": v, "growth": g, "beta": beta})
        # Fundamentals (EUR millions; per-share figures in EUR).
        shares = rng.uniform(40, 900)
        revenue = rng.uniform(400, 30000)
        margin = max(0.02, 0.04 + 0.22 * q + rng.gauss(0, 0.02))
        leverage = max(0.0, 3.5 * (1 - q) + rng.gauss(0, 0.6))  # net debt / EBIT
        growth = growth0 + 0.10 * (g - 0.5) + 0.03 * (q - 0.5)
        pe = max(6.0, 26 - 16 * v + 22 * (g - 0.3) + rng.gauss(0, 2))
        eps = revenue * margin * 0.72 / shares
        price = max(2.0, eps * pe)
        payout = min(0.95, max(0.0, yield0 * pe * rng.uniform(0.7, 1.3))) if yield0 * pe > 0.12 or rng.random() < 0.7 else 0.0
        dps = eps * payout
        history = [revenue * (1 - growth / 4) ** j / 4 for j in range(8, 0, -1)]  # last eight quarters, oldest first
        report_day = rng.randrange(63)
        trend, drift_left, drift_per_day, weak_quarters, recent = 0.0, 0, 0.0, 0, 0.0
        phi, trend_sd = 0.985, TREND / 252 * math.sqrt(1 - 0.985**2)

        def publish(day: int) -> None:  # reads the loop's current state when called
            ttm, prior = sum(history[-4:]), sum(history[-8:-4])
            ebit = ttm * margin
            sec.facts.append((day, {
                "revenue_ttm": round(ttm, 1), "revenue_growth_yoy_pct": round((ttm / prior - 1) * 100, 1), "quarters_of_shrinking_revenue": weak_quarters,
                "operating_margin_pct": round(margin * 100, 1), "net_income_ttm": round(ebit * 0.72, 1), "free_cash_flow_ttm": round(ebit * 0.72 * (0.6 + 0.5 * q), 1),
                "net_debt": round(leverage * ebit, 1), "eps_ttm": round(ebit * 0.72 / shares, 3), "dividend_per_share": round(dps, 3), "shares_outstanding_m": round(shares, 1),
            }))  # fmt: skip

        publish(0)
        for i, r in enumerate(regimes):
            sd = idio * r["corr"] / math.sqrt(252)
            trend = phi * trend + rng.gauss(0, trend_sd)
            ret = beta * market[i] + sector_noise[sector][i] + r["sectors"].get(sector, 0.0) / 252
            ret += ((q - 0.5) * r["quality"] + (v - 0.5) * r["value"] + (g - 0.5) * r["growth"]) / 252
            own = trend * r["mom"] - r["rev"] * recent / 60 + rng.gauss(0, sd) - sd * sd / 2
            recent = recent * (1 - 1 / 60) + own  # the last months' company-specific move
            ret += own + 0.0002 * r["events"] * r["jump"]  # offsets the average cost of profit warnings
            if drift_left:
                ret, drift_left = ret + drift_per_day, drift_left - 1
            jump = 0.0
            if i % 63 == report_day:  # quarterly results
                surprise = rng.gauss(0.5 * (q - 0.5) + r["earn"], 1.0)
                macro = 0.25 * r["ret"] / r["days"] * 63
                history.append(history[-4] * (1 + growth + 0.03 * surprise + macro))
                margin = min(0.45, max(0.005, margin + 0.006 * surprise + 0.3 * macro * margin))
                weak_quarters = weak_quarters + 1 if history[-1] < history[-5] else 0
                jump = 0.035 * surprise * r["jump"]
                drift_left, drift_per_day = 30, 0.4 * jump / 30  # the move continues for weeks (post-earnings drift)
                eps_now = sum(history[-4:]) * margin * 0.72 / shares
                if dps and dps > eps_now * 1.05 and rng.random() < 0.35 * r["events"]:
                    dps, jump = dps * 0.5, jump - 0.08
                    ev.append(Event(i, "dividend_cut", sec.isin, -0.9, f"{sec.name} halves its dividend as earnings no longer cover the payout"))
                elif dps and i % 252 < 63 and dps < eps_now * 0.6:
                    dps *= 1 + max(0.0, growth)
                publish(i)
                if abs(surprise) > 0.6:
                    word = "beats" if surprise > 0 else "misses"
                    extra = " and raises guidance" if surprise > 1.4 else " and cuts guidance" if surprise < -1.4 else ""
                    ev.append(Event(i, "earnings", sec.isin, max(-1.0, min(1.0, surprise / 2)), f"{sec.name} {word} quarterly expectations{extra}"))
                if dps and i % 63 == report_day:
                    sec.dividends[min(n - 1, i + 20)] = round(dps / 4, 4)
            roll = rng.random()
            if roll < 0.0012 * r["events"] * (1.6 - q):
                jump -= rng.uniform(0.10, 0.24) * r["jump"]
                margin *= 0.85
                ev.append(Event(i, "warning", sec.isin, -1.0, f"{sec.name} issues a profit warning"))
            elif roll < 0.0012 * r["events"] * (1.6 - q) + 0.00025:
                jump += rng.uniform(0.18, 0.32)
                ev.append(Event(i, "takeover", sec.isin, 0.9, f"{sec.name} receives a takeover offer at a premium"))
            elif roll > 1 - 0.0016:
                jump += 0.07 * r["jump"]
                drift_left, drift_per_day = 12, -0.075 * r["jump"] / 12  # fades completely
                ev.append(Event(i, "hype", sec.isin, 0.7, f"Social media buzz: {sec.name} said to be on the verge of a breakthrough", confirmed=False))
            elif roll > 1 - 0.0016 - 0.003:
                up = rng.random() < 0.5
                jump += 0.012 if up else -0.012
                ev.append(Event(i, "rating", sec.isin, 0.3 if up else -0.3, f"Analyst {'raises' if up else 'lowers'} price target for {sec.name}"))
            price = max(0.05, price * math.exp(ret + jump))
            sec.closes.append(round(price, 4))
        world.securities[sec.isin] = sec
    ev.sort(key=lambda e: e.day)
    return world


# ------------------------------------------------------------------ real

# Market phases of the last 25 years, by the calendar. End dates are inclusive.
PHASES = {
    "dotcom_bust_2000_03": ("2000-03-01", "2003-03-31"),
    "bull_2003_07": ("2003-04-01", "2007-06-30"),
    "financial_crisis_2007_09": ("2007-07-01", "2009-03-31"),
    "recovery_2009_10": ("2009-04-01", "2010-12-31"),
    "euro_crisis_2011_12": ("2011-05-01", "2012-07-31"),
    "bull_2012_15": ("2012-08-01", "2015-03-31"),
    "sideways_2015_16": ("2015-04-01", "2016-10-31"),
    "bull_2017": ("2017-01-01", "2017-12-31"),
    "selloff_2018": ("2018-01-01", "2018-12-31"),
    "covid_2020": ("2020-01-15", "2020-12-31"),
    "bull_2021": ("2021-01-01", "2021-12-31"),
    "rate_shock_2022": ("2022-01-01", "2022-12-31"),
    "bull_2023_24": ("2023-01-01", "2024-12-31"),
    "year_2025": ("2025-01-01", "2025-12-31"),
    "reports_2024_25": ("2024-05-01", "2025-12-31"),  # the only stretch with real annual reports and a year before to compare with
    "two_decades_2005_25": ("2005-01-01", "2025-12-31"),  # for the strategies with a horizon of years
    "tune_2005_15": ("2005-01-01", "2015-12-31"),  # parameters are chosen on this one
    "check_2016_25": ("2016-01-01", "2025-12-31"),  # and only checked on this one
}


def adjust(history: list[list[Any]], dividends: list[list[Any]]) -> tuple[list[list[Any]], list[list[Any]]]:
    """Scale away one-day level shifts of more than +80% or -45%.

    In the fetched histories every such move is a split the source did not adjust for or a
    bad first quote, not a market move (the largest real one-day loss is about 40%). Closes
    and dividends before the shift are rescaled to the later level.
    """
    factor, closes, factors = 1.0, [], {}
    for i in range(len(history) - 1, -1, -1):
        day, close = history[i]
        if closes and not 0.55 < history[i + 1][1] / close < 1.8:
            factor *= history[i + 1][1] / close
        closes.append([day, round(close * factor, 4)])
        factors[day] = factor
    closes.reverse()
    days = [day for day, _ in closes]
    scaled = []
    for day, amount in dividends:
        at = bisect.bisect_left(days, day)
        if at < len(days) and amount * factors[days[at]] < 0.3 * closes[at][1]:  # larger ones are unit errors in the source
            scaled.append([days[at], amount * factors[days[at]]])
    return closes, scaled


REPORT_LAG = 90  # days from the balance sheet date until the annual report is public


def facts_from_reports(reports: list[dict[str, Any]], days: list[str]) -> list[tuple[int, dict[str, Any]]]:
    """Point-in-time fundamentals from annual reports (EUR): each counts from `REPORT_LAG` days after its date.

    Same fields as the synthetic worlds, in millions. The first report has no year before it
    and is only used for comparison. A report with a gap in what the rules need is skipped.
    Banks and insurers report no operating income; their facts carry `financial: True` and no
    margin, and their free cash flow is not a measure of what they can pay.
    """
    need = ("revenue", "net_income", "eps", "shares")
    facts = []
    for before, report in zip(reports, reports[1:]):
        if any(not report.get(k) for k in ("revenue", "shares")) or any(report.get(k) is None for k in need) or not before.get("revenue"):
            continue
        public = (dt.date.fromisoformat(report["as_of"]) + dt.timedelta(days=REPORT_LAG)).isoformat()
        at = bisect.bisect_left(days, public)
        if at >= len(days):
            continue
        million = 1e6
        facts.append((at, {
            "revenue_ttm": report["revenue"] / million,
            "revenue_growth_yoy_pct": round((report["revenue"] / before["revenue"] - 1) * 100, 1),
            "quarters_of_shrinking_revenue": 4 if report["revenue"] < before["revenue"] else 0,
            "financial": report.get("operating_income") is None,
            "operating_margin_pct": None if report.get("operating_income") is None else round(report["operating_income"] / report["revenue"] * 100, 1),
            "net_income_ttm": report["net_income"] / million,
            "free_cash_flow_ttm": (report.get("free_cash_flow") or 0.0) / million,
            "net_debt": ((report.get("total_debt") or 0.0) - (report.get("cash") or 0.0)) / million,
            "eps_ttm": report["eps"],
            "dividend_per_share": round((report.get("dividends_paid") or 0.0) / report["shares"], 4),
            "shares_outstanding_m": report["shares"] / million,
        }))  # fmt: skip
    return facts


def from_histories(name: str, items: dict[str, dict[str, Any]]) -> World:
    """World from `{isin: {name, currency, history: [[day, close]], dividends: [[day, amount]]}}`.

    Closes are forward-filled over days without a trade; before the first close a security does not exist.
    """
    adjusted = {isin: adjust(item["history"], item.get("dividends") or []) for isin, item in items.items()}
    days = sorted({day for history, _ in adjusted.values() for day, _ in history})
    index = {day: i for i, day in enumerate(days)}
    world = World(name, [dt.date.fromisoformat(d) for d in days], {}, real=True)
    for isin, item in items.items():
        history, dividends = adjusted[isin]
        closes: list[float | None] = [None] * len(days)
        for day, close in history:
            closes[index[day]] = close
        last = None
        for i, close in enumerate(closes):
            last = close if close is not None else last
            closes[i] = last
        sec = Security(isin, item["name"], item.get("sector") or "", item.get("currency") or "EUR", closes)
        for day, amount in dividends:
            sec.dividends[index[day]] = sec.dividends.get(index[day], 0.0) + amount
        sec.facts = facts_from_reports(item.get("fundamentals") or [], days)
        if item.get("member_from"):
            sec.member_from = next((i for i, day in enumerate(days) if day >= item["member_from"]), len(days))
        if item.get("member_until"):
            sec.member_until = next((i for i, day in enumerate(days) if day >= item["member_until"]), None)
        world.securities[isin] = sec
    return world


def window(world: World, first: str, last: str) -> tuple[int, int]:
    """Day indexes of a calendar window, clipped to the world."""
    a, b = dt.date.fromisoformat(first), dt.date.fromisoformat(last)
    inside = [i for i, d in enumerate(world.days) if a <= d <= b]
    if not inside:
        raise ValueError(f"no trading days between {first} and {last}")
    return inside[0], inside[-1]


def load_real(path: Path, *more: Path) -> World:
    """The fetched histories of one or several universes, with the benchmarks of `benchmarks.json` next to them if present."""
    items: dict[str, Any] = {}
    for file in (path, *more):
        items.update(json.loads(file.read_text(encoding="utf-8"))["items"])
    world = from_histories("real", items)
    extra = path.with_name("benchmarks.json")
    for name, item in (json.loads(extra.read_text(encoding="utf-8"))["items"] if extra.exists() else {}).items():
        history, i, last = item["history"], 0, None
        series: list[float | None] = []
        for day in world.days:
            while i < len(history) and history[i][0] <= day.isoformat():
                last, i = history[i][1], i + 1
            series.append(last)
        world.benchmarks[name] = series
    return world
