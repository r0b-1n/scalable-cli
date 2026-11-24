"""Yahoo Finance: listing lookup by ISIN and daily closes. Keyless, unofficial endpoints.

Used only to feed the paper-trading mock with real prices (`sc-research prices sync`); the
research products keep reading quotes and charts through `sc`.
"""

from __future__ import annotations

import datetime as dt
import time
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


FUNDAMENTALS_URL = "https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
# Yahoo's name of an annual figure -> ours. About four fiscal years are served.
FUNDAMENTALS = {
    "TotalRevenue": "revenue",
    "OperatingIncome": "operating_income",
    "NetIncome": "net_income",
    "FreeCashFlow": "free_cash_flow",
    "TotalDebt": "total_debt",
    "CashAndCashEquivalents": "cash",
    "DilutedEPS": "eps",
    "OrdinarySharesNumber": "shares",
    "CashDividendsPaid": "dividends_paid",
}


def parse_fundamentals(data: Any) -> list[dict[str, Any]]:
    """Annual reports, oldest first: `{"as_of": "YYYY-MM-DD", "currency", revenue, ..., dividends_paid}` as reported."""
    reports: dict[str, dict[str, Any]] = {}
    try:
        for series in data["timeseries"]["result"]:
            kind = series["meta"]["type"][0]
            ours = FUNDAMENTALS.get(kind.removeprefix("annual"))
            for row in series.get(kind) or []:
                if ours and row and row.get("reportedValue", {}).get("raw") is not None:
                    report = reports.setdefault(row["asOfDate"], {"as_of": row["asOfDate"], "currency": row.get("currencyCode")})
                    report[ours] = abs(float(row["reportedValue"]["raw"])) if ours == "dividends_paid" else float(row["reportedValue"]["raw"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise http.HttpError(FUNDAMENTALS_URL, 200, f"unexpected Yahoo fundamentals response: {exc!r}") from exc
    return [reports[day] for day in sorted(reports)]


FUNDAMENTALS_TTL = 12 * 3600


def summary(reports: list[dict[str, Any]], today: dt.date | None = None) -> dict[str, Any] | None:
    """Ratios of the latest annual report against the one before; None without two reports.

    `caveats` names what a reader must not take at face value: figures the latest report
    lacks, a latest report that is old, a dividend larger than the profit.
    """
    if len(reports) < 2:
        return None
    last = reports[-1]
    # Growth is measured against the latest earlier year that has a revenue figure: the source has holes.
    before = next((r for r in reversed(reports[:-1]) if r.get("revenue")), reports[-2])
    caveats = []
    if before is not reports[-2]:
        caveats.append(f"the report for the year to {reports[-2]['as_of']} is incomplete; growth is measured against the year to {before['as_of']}")
    missing = [name for name in FUNDAMENTALS.values() if name not in last and name != "operating_income"]
    if missing:
        caveats.append(f"the latest report lacks: {', '.join(missing)}")
    age = ((today or dt.date.today()) - dt.date.fromisoformat(last["as_of"])).days
    if age > 500:
        caveats.append(f"the latest report is {age} days old; a newer fiscal year is missing")
    if (last.get("net_income") or 0) > 0 and (last.get("dividends_paid") or 0) > 1.5 * last["net_income"]:
        caveats.append("dividends paid are more than 1.5 times the net income: check for a special dividend or payouts to minorities")

    def ratio(a: Any, b: Any, scale: float = 100.0) -> float | None:
        return round(a / b * scale, 1) if a is not None and b else None

    net_debt = last["total_debt"] - last.get("cash", 0.0) if last.get("total_debt") is not None else None
    growth = None
    if (last.get("revenue") or 0) > 0 and (before.get("revenue") or 0) > 0:  # per year, also across an incomplete year
        years = max(1.0, round((dt.date.fromisoformat(last["as_of"]) - dt.date.fromisoformat(before["as_of"])).days / 365.25))
        growth = round(((last["revenue"] / before["revenue"]) ** (1 / years) - 1) * 100, 1)
    return {
        "fiscal_year_end": last["as_of"],
        "compared_with": before["as_of"],
        "currency": last.get("currency"),
        "revenue_growth_yoy_pct": growth,
        "operating_margin_pct": ratio(last.get("operating_income"), last.get("revenue")),
        "net_debt": net_debt,
        "net_debt_to_free_cash_flow_years": ratio(net_debt, last.get("free_cash_flow"), 1.0) if (last.get("free_cash_flow") or 0) > 0 else None,
        "dividends_of_free_cash_flow_pct": ratio(last.get("dividends_paid"), last.get("free_cash_flow")) if (last.get("free_cash_flow") or 0) > 0 else None,
        "dividends_of_net_income_pct": ratio(last.get("dividends_paid"), last.get("net_income")) if (last.get("net_income") or 0) > 0 else None,
        "caveats": caveats,
    }


def fundamentals(symbol: str) -> list[dict[str, Any]]:
    types = ",".join(f"annual{name}" for name in FUNDAMENTALS)
    url = f"{FUNDAMENTALS_URL}{urllib.parse.quote(symbol, safe='')}?type={types}&period1=0&period2={int(time.time())}"
    return parse_fundamentals(http.get_json(url, retries=1))


def listing(isin: str) -> dict[str, str] | None:
    params = {"q": isin, "quotesCount": "5", "newsCount": "0"}
    return parse_listing(http.get_json(f"{SEARCH_URL}?{urllib.parse.urlencode(params)}", retries=1))


def history(symbol: str, years: int = 5) -> dict[str, Any]:
    url = f"{CHART_URL}{urllib.parse.quote(symbol, safe='')}?range={years}y&interval=1d"
    return parse_history(http.get_json(url, retries=1))
