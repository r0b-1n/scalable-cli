"""Yahoo Finance: listing lookup by ISIN and daily closes. Keyless, unofficial endpoints.

Used only to feed the paper-trading mock with real prices (`sc-research prices sync`); the
research products keep reading quotes and charts through `sc`.
"""

from __future__ import annotations

import datetime as dt
import urllib.parse
from typing import Any

from .. import http

SEARCH_URL = "https://query2.finance.yahoo.com/v1/finance/search"
CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"


def parse_listing(data: Any) -> dict[str, str] | None:
    """First stock or ETF listing of a search answer: `{"symbol", "name"}`."""
    for quote in (data or {}).get("quotes") or []:
        if quote.get("quoteType") in ("EQUITY", "ETF") and quote.get("symbol"):
            return {"symbol": quote["symbol"], "name": quote.get("longname") or quote.get("shortname") or quote["symbol"]}
    return None


def parse_history(data: Any) -> dict[str, Any]:
    """`{"currency", "history": [["YYYY-MM-DD", close], ...]}` ascending; days without a close are dropped."""
    try:
        result = data["chart"]["result"][0]
        offset = dt.timedelta(seconds=result["meta"].get("gmtoffset") or 0)
        closes = result["indicators"]["quote"][0]["close"]
        rows = {
            (dt.datetime.fromtimestamp(ts, dt.UTC) + offset).date().isoformat(): round(close, 4)
            for ts, close in zip(result["timestamp"], closes, strict=True)
            if close is not None and close > 0
        }
        currency = result["meta"]["currency"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise http.HttpError(CHART_URL, 200, f"unexpected Yahoo chart response: {exc!r}") from exc
    return {"currency": currency, "history": [[day, rows[day]] for day in sorted(rows)]}


def listing(isin: str) -> dict[str, str] | None:
    params = {"q": isin, "quotesCount": "5", "newsCount": "0"}
    return parse_listing(http.get_json(f"{SEARCH_URL}?{urllib.parse.urlencode(params)}", retries=1))


def history(symbol: str, years: int = 5) -> dict[str, Any]:
    url = f"{CHART_URL}{urllib.parse.quote(symbol, safe='')}?range={years}y&interval=1d"
    return parse_history(http.get_json(url, retries=1))
