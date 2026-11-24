"""Long real price histories with dividends, for replaying real market phases.

Yahoo Finance's unofficial chart endpoint: `close` is adjusted for splits but not for
dividends, and dividends come split-adjusted, so both can be used together as they are.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
import urllib.parse
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sc_research import http
from sc_research.journal import data_dir
from sc_research.providers import yahoo


def default_path(name: str = "real") -> Path:
    """File of a fetched universe; "real" is the European default."""
    return data_dir() / "lab" / f"{name}.json"


def benchmarks_path() -> Path:
    return default_path().with_name("benchmarks.json")


# What a private investor would buy instead, as total-return series in EUR. Each entry lists
# (symbol, currency) from oldest to newest source; a later one replaces the earlier from its
# first day on, the earlier is scaled to meet it.
BENCHMARKS = {
    "sp500": {"note": "S&P 500 total return index, USD converted at the daily EUR/USD rate. No fund costs.", "sources": [("^SP500TR", "USD")]},
    "msci_world": {
        "note": "Xtrackers MSCI World Swap UCITS ETF 1C (accumulating, EUR) from 2008; before that the MSCI World price index in USD converted to EUR, which leaves out dividends (about 2% a year).",
        "sources": [("^990100-USD-STRD", "USD"), ("DBXW.DE", "EUR")],
    },
}
FX_SYMBOL = "EURUSD=X"  # USD per EUR, from December 2003


def _history(symbol: str) -> list[list[Any]]:
    url = f"{yahoo.CHART_URL}{urllib.parse.quote(symbol, safe='')}?period1=0&period2={int(time.time())}&interval=1d"
    return yahoo.parse_history(http.get_json(url, retries=1))["history"]


def to_eur(history: list[list[Any]], fx: list[list[Any]]) -> list[list[Any]]:
    """USD closes in EUR at the latest rate on or before each day; days before the first rate are dropped."""
    out, i, rate = [], 0, None
    for day, close in history:
        while i < len(fx) and fx[i][0] <= day:
            rate, i = fx[i][1], i + 1
        if rate:
            out.append([day, close / rate])
    return out


def splice(older: list[list[Any]], newer: list[list[Any]]) -> list[list[Any]]:
    """`newer`, preceded by `older` scaled to the level of `newer` on its first day."""
    first = newer[0][0]
    before = [row for row in older if row[0] < first]
    at = [close for day, close in older if day <= first]
    if not before or not at:
        return newer
    scale = newer[0][1] / at[-1]
    return [[day, close * scale] for day, close in before] + newer


def fetch_benchmarks(path: Path | None = None) -> dict[str, Any]:
    path = path or benchmarks_path()
    fx = _history(FX_SYMBOL)
    items = {}
    for name, spec in BENCHMARKS.items():
        series: list[list[Any]] = []
        for symbol, currency in spec["sources"]:
            history = _history(symbol)
            history = to_eur(history, fx) if currency == "USD" else history
            series = splice(series, history) if series else history
        items[name] = {"note": spec["note"], "history": [[day, round(close, 4)] for day, close in series]}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"source": "Yahoo Finance (unofficial)", "items": items}, separators=(",", ":")), encoding="utf-8")
    return {"path": str(path), "benchmarks": {name: [item["history"][0][0], item["history"][-1][0]] for name, item in items.items()}}


MONEY = ("revenue", "operating_income", "net_income", "free_cash_flow", "total_debt", "cash", "eps", "dividends_paid")


def fetch_fundamentals(path: Path | None = None) -> dict[str, Any]:
    """Add the annual reports Yahoo serves (about four years) to every security of a fetched universe, in EUR.

    Figures in USD are converted at the rate of the balance sheet date; other currencies are
    left out. Securities that already have reports are skipped, so an interrupted run resumes.
    """
    path = path or default_path()
    doc = json.loads(path.read_text(encoding="utf-8"))
    fx: list[list[Any]] | None = None
    added, failed, stopped = 0, [], None
    for isin, item in doc["items"].items():
        if "fundamentals" in item:
            continue
        try:
            reports = yahoo.fundamentals(item["symbol"])
            for report in reports:
                if report.get("currency") == "USD":
                    fx = fx or _history(FX_SYMBOL)
                    for key in MONEY:
                        if key in report:
                            report[key] = to_eur([[report["as_of"], report[key]]], fx)[0][1]
                    report["currency"] = "EUR"
            item["fundamentals"] = [r for r in reports if r.get("currency") == "EUR"]
            added += 1
        except http.RateLimited as exc:
            stopped = f"rate limited, run again later: {exc}"
            break
        except (http.HttpError, KeyError, IndexError, TypeError) as exc:
            failed.append({"isin": isin, "error": str(exc)})
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return {"path": str(path), "with_reports": sum(bool(i.get("fundamentals")) for i in doc["items"].values()), "added": added, "failed": failed, "stopped": stopped}


def parse_dividends(data: Any) -> list[list[Any]]:
    """`[["YYYY-MM-DD", amount], ...]` ascending from a chart answer requested with `events=div`."""
    result = data["chart"]["result"][0]
    offset = dt.timedelta(seconds=result["meta"].get("gmtoffset") or 0)
    rows = [
        [(dt.datetime.fromtimestamp(d["date"], dt.UTC) + offset).date().isoformat(), round(float(d["amount"]), 6)]
        for d in ((result.get("events") or {}).get("dividends") or {}).values()
        if d.get("amount") and d.get("date")
    ]
    return sorted(rows)


SP500_MEMBERS_URL = "https://en.wikipedia.org/w/index.php?title=List_of_S%26P_500_companies&action=raw"


def sp500_members(wikitext: str) -> dict[str, str]:
    """Ticker -> the day it joined the S&P 500, from the constituents table of Wikipedia's list (wikitext)."""
    out = {}
    for row in wikitext.split("id=\"constituents\"", 1)[-1].split("|}", 1)[0].split("\n|-"):
        symbol, day = re.search(r"Symbol\|([A-Z.]+)\}\}", row), re.search(r"\b(\d{4}-\d{2}-\d{2})\b", row)
        if symbol and day:
            out[symbol.group(1)] = day.group(1)
    return out


SP500_CHANGES_URL = "https://en.wikipedia.org/w/index.php?title=Historical_components_of_the_S%26P_500&action=raw"


def sp500_changes(wikitext: str) -> list[tuple[str, str, str]]:
    """(day, ticker added, ticker removed) from the changes table of Wikipedia's historical components (wikitext).

    Either ticker may be empty. The table is thin before 2011.
    """
    out, day = [], None
    for row in wikitext.split('id="changes"', 1)[-1].split("\n|}", 1)[0].split("\n|-"):
        cells = [line.lstrip("|").strip() for line in row.strip().split("\n") if line.startswith("|")]
        found = re.search(r"([A-Z][a-z]+ \d{1,2}, \d{4})", cells[0]) if cells else None
        if found:
            day, cells = dt.datetime.strptime(found.group(1), "%B %d, %Y").date().isoformat(), cells[1:]
        if day and len(cells) >= 4 and all(re.fullmatch(r"[A-Z.]{0,6}", cells[i]) for i in (0, 2)):
            out.append((day, cells[0], cells[2]))
    return out


def fetch_departed(path: Path, changes: list[tuple[str, str, str]], since: str = "2011-01-01") -> dict[str, Any]:
    """Add to a fetched universe the companies that left the index since `since`, as far as their prices still exist.

    Each gets `member_until` (it can be held after that day, not bought) and, where the table
    has it, `member_from`. A ticker counts only if its history begins a year or more before it
    left: a ticker handed on to another company begins later. Companies whose prices are gone
    (most takeovers, every bankruptcy) stay missing.
    """
    have = {item["symbol"].replace("-", ".") for item in json.loads(path.read_text(encoding="utf-8"))["items"].values()}
    left = {ticker: day for day, _, ticker in reversed(changes) if ticker and day >= since and ticker not in have}  # the last time it left
    joined: dict[str, str] = {}
    for day, ticker, _ in changes:  # newest first: keep the last admission before it left
        if ticker in left and day < left[ticker]:
            joined.setdefault(ticker, day)
    keys = {f"LEFT-{ticker}": ticker for ticker in left}
    result = fetch(keys, path, known={key: {"symbol": ticker.replace(".", "-"), "name": ticker} for key, ticker in keys.items()})
    data = json.loads(path.read_text(encoding="utf-8"))
    kept = 0
    for key, ticker in keys.items():
        item = data["items"].get(key)
        if not item:
            continue
        if item["history"][0][0] > (dt.date.fromisoformat(left[ticker]) - dt.timedelta(days=365)).isoformat():
            del data["items"][key]  # another company under an old ticker
            continue
        item["member_until"], kept = left[ticker], kept + 1
        if ticker in joined:
            item["member_from"] = joined[ticker]
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return {"path": str(path), "left_since": since, "left": len(left), "with_prices": kept, "stopped": result["stopped"]}


DAX_MEMBERS_URL = "https://de.wikipedia.org/w/index.php?title=DAX&action=raw"


def dax_members(wikitext: str) -> dict[str, str]:
    """Ticker -> the day it (last) joined the DAX, from the constituents table of the German Wikipedia (wikitext)."""
    out = {}
    for row in wikitext.split("\n|-"):
        symbol, day = re.search(r"^\|([A-Z0-9]{2,5})\|\|", row, re.M), re.search(r"DatumZelle\|(\d{4}-\d{2}-\d{2})", row)
        if symbol and day:
            out[symbol.group(1)] = day.group(1)
    return out


CAC_MEMBERS_URL = "https://fr.wikipedia.org/w/index.php?title=CAC_40&action=raw"
_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def cac_members(wikitext: str) -> dict[str, str]:
    """Ticker -> the day it (first) joined the CAC 40, from the constituents table of the French Wikipedia (wikitext).

    A company that left and came back keeps its first day, so a few are seen too early.
    """
    out = {}
    for row in wikitext.split("Entrée dans l'indice", 1)[-1].split("\n|}", 1)[0].split("\n|-"):
        symbol = re.search(r"^\| ?([A-Z0-9]{2,5})\s*$", row, re.M)
        day = re.search(r"\{\{[dD]ate\|(\d{1,2})(?:er)?\|([a-zéû]+)\|(\d{4})\}\}", row)
        if symbol and day and day.group(2) in _MOIS:
            out[symbol.group(1)] = f"{day.group(3)}-{_MOIS.index(day.group(2)) + 1:02d}-{int(day.group(1)):02d}"
    return out


MEMBERS = {"sp500": (SP500_MEMBERS_URL, sp500_members), "dax": (DAX_MEMBERS_URL, dax_members), "cac40": (CAC_MEMBERS_URL, cac_members)}


def add_members(path: Path, members: dict[str, str]) -> dict[str, Any]:
    """Write `member_from` into a fetched universe: a rule may buy a security only from the day it joined the index.

    That takes out part of what today's list of members gives away (nobody knew in 2005 which
    companies would be in the index in 2025); the companies that left the index are still missing.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    dated = 0
    for item in data["items"].values():
        day = members.get(item["symbol"].replace("-", ".")) or members.get(item["symbol"].split(".")[0])  # BRK-B is BRK.B there, ADS.DE is ADS
        if day:
            item["member_from"], dated = day, dated + 1
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return {"path": str(path), "securities": len(data["items"]), "dated": dated}


def fetch(isins: Iterable[str], path: Path | None = None, *, known: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fetch the full daily history of each ISIN into `path`, in EUR.

    USD listings are converted at the daily EUR/USD rate, closes and dividends alike, and
    therefore start in December 2003. Other currencies are skipped.

    Securities already in the file are skipped, so an interrupted run resumes. `known` maps
    ISIN to `{"symbol", "name"}` (a prices file of `sc-research prices sync`) and saves the lookups.
    """
    path = path or default_path()
    items: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else {}
    fetched, failed, stopped = 0, [], None
    fx: list[list[Any]] | None = None
    for isin in dict.fromkeys(isins):
        if isin in items:
            continue
        try:
            found = (known or {}).get(isin) or yahoo.listing(isin)
            if not found:
                failed.append({"isin": isin, "error": "no listing found"})
                continue
            url = f"{yahoo.CHART_URL}{urllib.parse.quote(found['symbol'], safe='')}?period1=0&period2={int(time.time())}&interval=1d&events=div"  # range=max answers in months
            data = http.get_json(url, retries=1)
            parsed = yahoo.parse_history(data)
            dividends = parse_dividends(data)
            if parsed["currency"] == "USD":
                fx = fx or _history(FX_SYMBOL)
                parsed = {"currency": "EUR", "history": [[day, round(close, 4)] for day, close in to_eur(parsed["history"], fx)]}
                dividends = [[day, round(amount, 6)] for day, amount in to_eur(dividends, fx)]
            if parsed["currency"] != "EUR" or len(parsed["history"]) < 600:
                failed.append({"isin": isin, "error": f"{found['symbol']}: {parsed['currency']}, {len(parsed['history'])} closes"})
                continue
            items[isin] = {"name": found["name"], "symbol": found["symbol"], **parsed, "dividends": dividends}
            fetched += 1
        except http.RateLimited as exc:
            stopped = f"rate limited, run again later: {exc}"
            break
        except (http.HttpError, KeyError, IndexError, TypeError) as exc:
            failed.append({"isin": isin, "error": str(exc)})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"source": "Yahoo Finance (unofficial)", "items": items}, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return {"path": str(path), "securities": len(items), "fetched": fetched, "failed": failed, "stopped": stopped}
