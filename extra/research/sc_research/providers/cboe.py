"""Cboe delayed option quotes -> dealer gamma exposure (GEX). Keyless, US-listed underlyings only.

GEX per contract = gamma * open interest * 100 shares * spot^2 * 1%: the dollar
amount dealers must hedge for a 1% move. Sign convention is the usual
assumption that dealers are long calls and short puts (calls +, puts -); real
positioning is unknown, so treat every figure as a model, not a measurement.
"""

from __future__ import annotations

import re
from typing import Any

from .. import http
from ..provenance import Unavailable

URL = "https://cdn.cboe.com/api/global/delayed_quotes/options/{}.json"
TTL = 900  # quotes are delayed 15 minutes anyway
TICKER_RE = re.compile(r"[A-Z]{1,6}")
OPTION_RE = re.compile(r"(\d{2})(\d{2})(\d{2})([CP])(\d{8})$")
STRIKE_RANGE = 0.2  # strikes within +-20% of spot
MAX_EXPIRIES = 8


def option_chain(ticker: str) -> dict[str, Any]:
    if not TICKER_RE.fullmatch(ticker or ""):
        raise Unavailable(f"no plain US ticker ({ticker!r}); Cboe covers US-listed underlyings only")
    try:
        return http.get_json(URL.format(ticker))
    except http.HttpError as exc:
        raise Unavailable(f"no Cboe option chain for {ticker}: {exc}"[:300]) from exc


def gamma_exposure(chain: dict[str, Any]) -> dict[str, Any]:
    data = chain.get("data") or {}
    spot = data.get("current_price")
    if not spot or not data.get("options"):
        raise Unavailable("Cboe returned no spot price or no options")
    cells: dict[tuple[float, str], dict[str, float]] = {}
    today = (chain.get("timestamp") or "")[:10]
    for o in data["options"]:
        m = OPTION_RE.search(o.get("option") or "")
        gamma, oi = o.get("gamma") or 0, o.get("open_interest") or 0
        if not m or not gamma or not oi:
            continue
        strike, expiry = int(m[5]) / 1000, f"20{m[1]}-{m[2]}-{m[3]}"
        # Contracts expiring on the quote day have huge at-the-money gamma that is gone by the close.
        if abs(strike / spot - 1) > STRIKE_RANGE or expiry <= today:
            continue
        cell = cells.setdefault((strike, expiry), {"call": 0.0, "put": 0.0})
        cell["call" if m[4] == "C" else "put"] += gamma * oi * 100 * spot * spot * 0.01
    if not cells:
        raise Unavailable("no open interest with gamma near the spot price")

    strikes = sorted({s for s, _ in cells})
    expiries = sorted({e for _, e in cells})[:MAX_EXPIRIES]
    by_strike = []
    for s in strikes:
        call = sum(c["call"] for (strike, _), c in cells.items() if strike == s)
        put = sum(c["put"] for (strike, _), c in cells.items() if strike == s)
        by_strike.append({"strike": s, "call_gex": round(call), "put_gex": round(-put), "net_gex": round(call - put)})

    # Approximate flip: the strike where net GEX accumulated from below turns positive.
    flip, running = None, 0.0
    for row in by_strike:
        before, running = running, running + row["net_gex"]
        if before < 0 <= running:
            flip = row["strike"]
    return {
        "underlying": data.get("symbol"),
        "spot": spot,
        "quotes_as_of": chain.get("timestamp"),
        "unit": "USD of dealer hedging per 1% move; calls +, puts - (assumed dealer positioning)",
        "strike_range_pct": STRIKE_RANGE * 100,
        "total_net_gex": round(sum(r["net_gex"] for r in by_strike)),
        "call_wall": max(by_strike, key=lambda r: r["call_gex"])["strike"],
        "put_wall": min(by_strike, key=lambda r: r["put_gex"])["strike"],
        "gamma_flip_approx": flip,
        "by_strike": by_strike,
        "heatmap": {
            "expiries": expiries,
            "strikes": strikes,
            "net_gex": [[round(cells[(s, e)]["call"] - cells[(s, e)]["put"]) if (s, e) in cells else 0 for e in expiries] for s in strikes],
        },
    }
