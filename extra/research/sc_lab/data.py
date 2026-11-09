"""Long real price histories with dividends, for replaying real market phases.

Yahoo Finance's unofficial chart endpoint: `close` is adjusted for splits but not for
dividends, and dividends come split-adjusted, so both can be used together as they are.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
import urllib.parse
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sc_research import http
from sc_research.journal import data_dir
from sc_research.providers import yahoo


def default_path() -> Path:
    return data_dir() / "lab" / "real.json"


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


def fetch(isins: Iterable[str], path: Path | None = None, *, known: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fetch the full daily history of each ISIN into `path`. EUR listings only: the lab has no FX history.

    Securities already in the file are skipped, so an interrupted run resumes. `known` maps
    ISIN to `{"symbol", "name"}` (a prices file of `sc-research prices sync`) and saves the lookups.
    """
    path = path or default_path()
    items: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else {}
    fetched, failed, stopped = 0, [], None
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
            if parsed["currency"] != "EUR" or len(parsed["history"]) < 600:
                failed.append({"isin": isin, "error": f"{found['symbol']}: {parsed['currency']}, {len(parsed['history'])} closes"})
                continue
            items[isin] = {"name": found["name"], "symbol": found["symbol"], **parsed, "dividends": parse_dividends(data)}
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
