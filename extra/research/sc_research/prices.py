"""Real daily closes for the paper-trading mock (`scalable-mock --prices-file`).

File: `{"synced_at", "source", "items": {ISIN: {"name", "symbol", "currency", "synced", "history"}}}`.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .http import HttpError, RateLimited
from .journal import data_dir
from .providers import yahoo

CURRENCIES = ("EUR", "USD")  # all the mock converts
# Synced with every universe: instruments a playbook reads without trading them.
# LU0274208692 is the MSCI World ETF that momentum-defensive uses as its market signal.
REFERENCE = ("LU0274208692",)


def default_path() -> Path:
    return data_dir() / "prices.json"


def sync(isins: Iterable[str], path: Path | None = None, *, today: dt.date | None = None) -> dict[str, Any]:
    """Fetch five years of daily closes per ISIN into `path`, keeping what is already there.

    Securities synced today are skipped, so an interrupted run resumes. A failed security keeps
    its previous history. A rate limit ends the run early; what was fetched is still written.
    """
    path = path or default_path()
    day = (today or dt.date.today()).isoformat()
    items: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else {}
    synced = skipped = 0
    failed: list[dict[str, str]] = []
    stopped = None
    for isin in dict.fromkeys(isins):
        old = items.get(isin)
        if old and old.get("synced") == day:
            skipped += 1
            continue
        try:
            found = old or yahoo.listing(isin)
            if not found:
                failed.append({"isin": isin, "error": "no listing found"})
                continue
            data = yahoo.history(found["symbol"])
            if data["currency"] not in CURRENCIES or not data["history"]:
                failed.append({"isin": isin, "error": f"{found['symbol']}: unsupported currency {data['currency']} or no closes"})
                continue
            items[isin] = {"name": found["name"], "symbol": found["symbol"], "synced": day, **data}
            synced += 1
        except RateLimited as exc:
            stopped = f"rate limited, run again later: {exc}"
            break
        except HttpError as exc:
            failed.append({"isin": isin, "error": str(exc)})

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    out = {"synced_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "source": "Yahoo Finance (unofficial)", "items": items}
    tmp.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)  # the mock re-reads on change and must never see half a file
    return {"path": str(path), "securities": len(items), "synced": synced, "skipped": skipped, "failed": failed, "stopped": stopped}


def what_if(source: Path, out: Path, changes: dict[str, float], days: int = 45) -> dict[str, Any]:
    """Write a copy of a prices file in which the last `days` closes drift to a different level.

    `changes` maps an ISIN, or "*" for every security without an entry of its own, to the change
    in percent that the last close ends with; the closes before it move there in equal steps.
    For testing how the agents behave in a market that did not happen (a crash, a rally, one
    stock collapsing): start the mock with the copy and a data directory of its own. Never
    write over the real file, which `out == source` would do.
    """
    if out.resolve() == source.resolve():
        raise ValueError("write the what-if prices to another file than the real ones")
    doc = json.loads(source.read_text(encoding="utf-8"))
    unknown = set(changes) - set(doc["items"]) - {"*"}
    if unknown:
        raise ValueError(f"not in the prices file: {sorted(unknown)}")
    moved = 0
    for isin, item in doc["items"].items():
        pct = changes.get(isin, changes.get("*"))
        if pct is None or pct <= -100:
            continue
        tail = item["history"][-days:]
        for step, row in enumerate(tail, start=1):
            row[1] = round(row[1] * (1 + pct / 100 * step / len(tail)), 4)
        moved += 1
    doc["source"] = f"{doc.get('source')} with what-if changes {changes} over the last {days} closes"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return {"path": str(out), "securities": len(doc["items"]), "changed": moved, "days": days}
