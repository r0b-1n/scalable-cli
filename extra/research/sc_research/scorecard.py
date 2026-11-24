"""How the strategies have done so far, from the journal: money and ratings against an ETF.

Replays (`sc_lab`) test rules on history. This reads what actually happened, on paper or live:
- per strategy, the gain of its executed orders against putting the same euros into the
  reference ETF on the same days (and taking them out on the days of the sells);
- per strategy and score, what a rated security did since the rating, and against the ETF.

Read-only. It needs time to mean anything: a few weeks of ratings are noise.
"""

from __future__ import annotations

import bisect
import datetime as dt
from collections.abc import Callable
from statistics import fmean
from typing import Any

from . import metrics, prices
from .journal import Journal
from .providers import ecb
from .provenance import now_iso
from .research import SC_TTL, Research

Series = list[tuple[dt.datetime, float]]


def _at(series: Series, when: dt.datetime) -> float | None:
    """Last price on or before `when`; the first one if `when` is earlier than the series."""
    if not series:
        return None
    i = bisect.bisect_right(series, (when, float("inf")))
    return series[max(0, i - 1)][1]


def _when(text: str) -> dt.datetime:
    when = dt.datetime.fromisoformat(text)
    return when if when.tzinfo else when.replace(tzinfo=dt.UTC)


def build(journal: Journal, price_eur: Callable[[str], float | None], price: Callable[[str], float | None], benchmark: Series, *, strategy_id: str | None = None, now: dt.datetime | None = None) -> dict[str, Any]:  # fmt: skip
    """`price_eur(isin)` values positions, `price(isin)` is in the listing's own currency like the price stored with a rating."""
    now = now or dt.datetime.now(dt.UTC)
    last = _at(benchmark, now)
    orders = journal.orders(strategy_id=strategy_id, limit=100_000)
    money = []
    for sid in sorted({o["strategy_id"] for o in orders}):
        mine = [o for o in orders if o["strategy_id"] == sid]
        positions = journal.positions(sid)
        values = [(p, price_eur(p["isin"])) for p in positions]
        unpriced = [p["isin"] for p, quote in values if quote is None]
        unrealised = sum(p["shares"] * quote - p["cost"] for p, quote in values if quote is not None)
        instead: float | None = 0.0
        for o in mine:  # the same euros into the ETF on the same day, out again on the day of a sell
            then = _at(benchmark, _when(o["created_at"]))
            if not last or not then:
                instead = None
                break
            instead += (1 if o["side"] == "buy" else -1) * float(o["notional"] or 0) * (last / then - 1)
        realised = journal.realised(sid)
        money.append({
            "strategy_id": sid,
            "orders": len(mine),
            "invested_eur": journal.invested(sid),
            "realised_eur": realised,
            "unrealised_eur": round(unrealised, 2),
            "gain_eur": round(realised + unrealised, 2),
            "etf_instead_gain_eur": None if instead is None else round(instead, 2),
            "positions_without_price": unpriced,
        })  # fmt: skip

    groups: dict[tuple[str, int], list[tuple[float, float | None, int]]] = {}
    unrated = 0
    for r in journal.ratings(strategy_id=strategy_id, limit=100_000):
        current = price(r["isin"]) if r["price"] else None
        if not current:
            unrated += 1
            continue
        when = _when(r["created_at"])
        then = _at(benchmark, when)
        since = (current / r["price"] - 1) * 100
        excess = since - (last / then - 1) * 100 if last and then else None
        groups.setdefault((r["strategy_id"], r["score"]), []).append((since, excess, (now - when).days))
    ratings = [
        {
            "strategy_id": sid,
            "score": score,
            "ratings": len(g),
            "mean_return_pct": round(fmean(x[0] for x in g), 2),
            "mean_vs_etf_pct": round(fmean(x[1] for x in g), 2) if all(x[1] is not None for x in g) else None,
            "up_pct": round(sum(x[0] > 0 for x in g) / len(g) * 100),
            "mean_age_days": round(fmean(x[2] for x in g)),
        }
        for (sid, score), g in sorted(groups.items())
    ]
    return {
        "generated_at": now_iso(),
        "target": journal.target,
        "benchmark_isin": prices.REFERENCE[0],
        "money": money,
        "ratings": ratings,
        "ratings_without_price": unrated,
        "guidance": "gain_eur leaves out fees and dividends. A higher score should come with a higher mean_return_pct; with few ratings or a short age this is noise.",
    }


def report(research: Research, journal: Journal, strategy_id: str | None = None) -> dict[str, Any]:
    """`build` with quotes and the ETF's history from `sc`."""
    quotes: dict[str, tuple[float, str] | None] = {}

    def quote(isin: str) -> tuple[float, str] | None:
        if isin not in quotes:
            data = (research.quote(isin).get("data") or {}).get("result") or {}
            mid = data.get("quote_mid_price")
            quotes[isin] = (float(mid), data.get("quote_currency") or "EUR") if mid else None
        return quotes[isin]

    def price(isin: str) -> float | None:
        found = quote(isin)
        return found[0] if found else None

    def price_eur(isin: str) -> float | None:
        found = quote(isin)
        if not found or found[1] == "EUR":
            return found[0] if found else None
        rates, _ = research._fx([found[1]])
        return ecb.convert(found[0], found[1], "EUR", rates)

    points: set[tuple[dt.datetime, float]] = set()
    for timeframe in ("max", "1y"):  # the long chart is sampled coarsely; the last year fills in the recent days
        chart, _ = research._sc(["broker", "chart", "--isin", prices.REFERENCE[0], "--timeframe", timeframe], SC_TTL[f"chart_{timeframe}"])
        points.update(metrics.series(chart.get("result", chart)))
    return build(journal, price_eur, price, sorted(points), strategy_id=strategy_id)
