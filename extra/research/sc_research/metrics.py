"""Technical metrics derived locally from `sc broker chart` price series.

Chart series are not evenly spaced (a 1y series can have a point every ~3 days,
`max` is weekly), so everything time-based is computed over calendar time:
moving averages over the last N calendar days, volatility from realised
variance per year. Sample-based indicators say so in their name and come with
the median sampling interval.
"""

from __future__ import annotations

import datetime as dt
import math
from statistics import fmean, median
from typing import Any


def _ts(s: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def series(chart: dict[str, Any]) -> list[tuple[dt.datetime, float]]:
    """Sorted (time, price) points; non-positive or missing prices are dropped."""
    points = []
    for p in chart.get("data_points") or []:
        price = p.get("mid_price")
        if p.get("timestamp_utc") and price is not None and float(price) > 0:
            points.append((_ts(p["timestamp_utc"]), float(price)))
    points.sort()
    return points


def sma_days(points: list[tuple[dt.datetime, float]], days: int) -> float | None:
    """Mean price over the last `days` calendar days; None if the series is shorter."""
    if not points or (points[-1][0] - points[0][0]).days < days:
        return None
    cutoff = points[-1][0] - dt.timedelta(days=days)
    return fmean(p for t, p in points if t >= cutoff)


def rsi(prices: list[float], n: int = 14) -> float | None:
    """Wilder's RSI over `n` samples. A series with no movement is neutral (50)."""
    if len(prices) <= n:
        return None
    deltas = [b - a for a, b in zip(prices, prices[1:])]
    gain = fmean(max(d, 0) for d in deltas[:n])
    loss = fmean(max(-d, 0) for d in deltas[:n])
    for d in deltas[n:]:
        gain = (gain * (n - 1) + max(d, 0)) / n
        loss = (loss * (n - 1) + max(-d, 0)) / n
    if gain == 0 and loss == 0:
        return 50.0
    if loss == 0:
        return 100.0
    return round(100 - 100 / (1 + gain / loss), 2)


def max_drawdown(points: list[tuple[dt.datetime, float]]) -> dict[str, Any] | None:
    if len(points) < 2:
        return None
    peak_t, peak = points[0]
    worst = (0.0, peak_t, points[0][0])
    for t, p in points:
        if p > peak:
            peak_t, peak = t, p
        dd = p / peak - 1
        if dd < worst[0]:
            worst = (dd, peak_t, t)
    return {"pct": round(worst[0] * 100, 2), "peak_at": worst[1].isoformat(), "trough_at": worst[2].isoformat()}


def realised_volatility(points: list[tuple[dt.datetime, float]]) -> float | None:
    """Annualised volatility from realised variance over calendar time.

    sqrt(sum of squared log returns / years): unbiased by irregular spacing,
    unlike stdev(returns) * sqrt(periods per year).
    """
    if len(points) < 3:
        return None
    years = (points[-1][0] - points[0][0]).total_seconds() / (365.25 * 86400)
    if years <= 0:
        return None
    squared = sum(math.log(b / a) ** 2 for (_, a), (_, b) in zip(points, points[1:]))
    return round(math.sqrt(squared / years) * 100, 2)


def correlation(a: list[tuple[dt.datetime, float]], b: list[tuple[dt.datetime, float]], days: int = 183) -> float | None:
    """Correlation of the returns of two price series over the last `days`, between the dates both have.

    None with fewer than 30 common returns or a series that did not move.
    """
    if not a or not b:
        return None
    since = (min(a[-1][0], b[-1][0]) - dt.timedelta(days=days)).date()
    other = {t.date(): p for t, p in b}
    pairs = [(p, other[t.date()]) for t, p in a if t.date() >= since and t.date() in other]
    ra = [q[0] / p[0] - 1 for p, q in zip(pairs, pairs[1:])]
    rb = [q[1] / p[1] - 1 for p, q in zip(pairs, pairs[1:])]
    if len(ra) < 30:
        return None
    ma, mb = fmean(ra), fmean(rb)
    spread = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / spread if spread else None


def summarize(chart: dict[str, Any], *, technicals: bool = True) -> dict[str, Any]:
    pts = series(chart)
    if len(pts) < 2:
        return {"points": len(pts), "insufficient_data": True}
    prices = [p for _, p in pts]
    first_t, first = pts[0]
    last_t, last = pts[-1]
    years = (last_t - first_t).total_seconds() / (365.25 * 86400)
    hi, lo = max(prices), min(prices)
    gaps = [(b - a).total_seconds() / 86400 for (a, _), (b, _) in zip(pts, pts[1:])]
    out: dict[str, Any] = {
        "timeframe": chart.get("timeframe"),
        "currency": chart.get("currency"),
        "points": len(pts),
        "median_sampling_days": round(median(gaps), 2),
        "from": first_t.isoformat(),
        "to": last_t.isoformat(),
        "first": round(first, 4),
        "last": round(last, 4),
        "return_pct": round((last / first - 1) * 100, 2),
        "high": round(hi, 4),
        "low": round(lo, 4),
        "below_high_pct": round((last / hi - 1) * 100, 2),
        "above_low_pct": round((last / lo - 1) * 100, 2),
        "volatility_annualized_pct": realised_volatility(pts),
        "max_drawdown": max_drawdown(pts),
    }
    if years >= 1.5:
        out["cagr_pct"] = round(((last / first) ** (1 / years) - 1) * 100, 2)
    for weeks in (50, 200):
        avg = sma_days(pts, weeks * 7)
        if avg is not None:
            out[f"sma_{weeks}w"] = round(avg, 4)
            out[f"vs_sma_{weeks}w_pct"] = round((last / avg - 1) * 100, 2)
    if technicals:
        out["rsi_14_samples"] = rsi(prices)
        for days in (20, 50, 200):
            avg = sma_days(pts, days)
            if avg is not None:
                out[f"sma_{days}d"] = round(avg, 4)
                out[f"vs_sma_{days}d_pct"] = round((last / avg - 1) * 100, 2)
    return out


Points = list[tuple[dt.datetime, float]]
FIB_RATIOS = (0.236, 0.382, 0.5, 0.618, 0.786)


def rolling_sma(points: Points, days: int) -> Points:
    """The `days`-calendar-day average at every point that has that much history behind it."""
    out, window, start = [], 0.0, 0
    for i, (t, p) in enumerate(points):
        window += p
        while points[start][0] < t - dt.timedelta(days=days):
            window -= points[start][1]
            start += 1
        if (t - points[0][0]).days >= days:
            out.append((t, window / (i - start + 1)))
    return out


def swings(points: Points, threshold_pct: float) -> list[dict[str, Any]]:
    """ZigZag pivots: alternating highs and lows separated by moves of at least `threshold_pct`.

    The last pivot is provisional: it is the extreme since the previous pivot and
    moves as long as the current leg continues.
    """
    if len(points) < 2:
        return []
    k = threshold_pct / 100
    hi = lo = points[0]
    kind = None  # kind of the provisional pivot being tracked
    pivots: list[tuple[str, tuple[dt.datetime, float]]] = []
    for point in points[1:]:
        price = point[1]
        if kind != "low" and price > hi[1]:
            hi = point
        if kind != "high" and price < lo[1]:
            lo = point
        if kind != "low" and price <= hi[1] * (1 - k):
            pivots.append(("high", hi))
            kind, lo = "low", point
        elif kind != "high" and price >= lo[1] * (1 + k):
            pivots.append(("low", lo))
            kind, hi = "high", point
    if kind:
        pivots.append((kind, lo if kind == "low" else hi))
    return [{"kind": kind, "at": t.isoformat(), "price": round(p, 4)} for kind, (t, p) in pivots]


def fibonacci(pivots: list[dict[str, Any]], last: float) -> dict[str, Any] | None:
    """Retracement levels of the latest swing (previous pivot -> provisional pivot)."""
    if len(pivots) < 2:
        return None
    start, end = pivots[-2], pivots[-1]
    move = end["price"] - start["price"]
    return {
        "swing": {"from": start, "to": end, "direction": "up" if move > 0 else "down"},
        "levels": {f"{r:.3f}": round(end["price"] - move * r, 4) for r in FIB_RATIOS},
        "retraced_pct": round((end["price"] - last) / move * 100, 1),
    }


def elliott(pivots: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Checks the three hard Elliott rules on the last six pivots read as a 5-wave impulse.

    Wave counting is ambiguous by nature: this is one mechanical candidate at one
    swing threshold, to be read as a hypothesis and never as a forecast.
    """
    if len(pivots) < 6:
        return None
    p = [x["price"] for x in pivots[-6:]]
    sign = 1 if p[1] > p[0] else -1
    w1, w3, w5 = (sign * (p[i + 1] - p[i]) for i in (0, 2, 4))
    rules = {
        "wave2_holds_start_of_wave1": sign * (p[2] - p[0]) > 0,
        "wave3_not_shortest": w3 > 0 and w3 >= min(w1, w5),
        "wave4_no_overlap_with_wave1": sign * (p[4] - p[1]) > 0,
    }
    return {
        "candidate": "5-wave impulse",
        "direction": "up" if sign > 0 else "down",
        "pivots": pivots[-6:],
        "rules": rules,
        "valid": all(rules.values()) and w5 > 0,
        "wave5_provisional": True,
        "note": "one mechanical count at this swing threshold; alternative counts exist",
    }


def technical_analysis(chart: dict[str, Any], swing_pct: float) -> dict[str, Any]:
    pts = series(chart)
    out = summarize(chart, technicals=False)
    if len(pts) < 2:
        return out
    pivots = swings(pts, swing_pct)
    return {
        **{k: out.get(k) for k in ("timeframe", "currency", "points", "median_sampling_days", "from", "to", "last", "sma_50w", "vs_sma_50w_pct", "sma_200w", "vs_sma_200w_pct")},
        "swing_threshold_pct": swing_pct,
        "swings": pivots[-12:],
        "fibonacci": fibonacci(pivots, pts[-1][1]),
        "elliott": elliott(pivots),
    }
