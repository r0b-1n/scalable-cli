"""Index universes: ISIN lists for DAX 40, EURO STOXX 50, S&P 500 and Nasdaq 100.

The lists ship as `extra/research/universes/<name>.json` and are rebuilt with
`sc-research universe build` from the published holdings of physically
replicating Xtrackers ETFs (the only free source found that carries ISINs for
all four indices). "holdings" and "watchlist" are dynamic and live in `Research`.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from . import http
from .provenance import now_iso

DIR = Path(__file__).resolve().parent.parent / "universes"
SOURCE_URL = "https://etf.dws.com/etfdata/export/DEU/DEU/excel/product/constituent/{}/"
# universe name -> ISIN of the ETF whose holdings stand in for the index
SOURCES = {
    "dax40": "LU0274211480",
    "eurostoxx50": "LU0380865021",
    "sp500": "IE00BM67HW99",
    "nasdaq100": "IE00BMFKG444",
}
DYNAMIC = ("holdings", "watchlist")
ISIN_RE = re.compile(r"[A-Z]{2}[A-Z0-9]{9}[0-9]")
MIN_ITEMS = 30  # fewer means the source layout changed; keep the old list
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def load(name: str) -> dict[str, Any]:
    if name not in SOURCES:
        raise ValueError(f"universe must be one of {[*SOURCES, *DYNAMIC]}")
    path = DIR / f"{name}.json"
    if not path.exists():
        raise ValueError(f"universe {name!r} is not built yet; run `sc-research universe build {name}`")
    return json.loads(path.read_text(encoding="utf-8"))


def isins(name: str) -> list[str]:
    return [item["isin"] for item in load(name)["items"]]


def _rows(xlsx: bytes) -> list[list[str]]:
    """Cell texts of the first worksheet (shared strings resolved)."""
    with zipfile.ZipFile(io.BytesIO(xlsx)) as z:
        strings = ["".join(t.text or "" for t in si.iter(f"{_NS}t")) for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{_NS}si")]
        sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
        rows = []
        for row in ElementTree.fromstring(z.read(sheet)).iter(f"{_NS}row"):
            cells = []
            for c in row.iter(f"{_NS}c"):
                v = c.find(f"{_NS}v")
                text = v.text or "" if v is not None else ""
                cells.append(strings[int(text)] if c.get("t") == "s" else text)
            rows.append(cells)
        return rows


def parse_constituents(xlsx: bytes) -> list[dict[str, Any]]:
    """Equity rows of an Xtrackers constituent export, largest weight first."""
    rows = _rows(xlsx)
    header = next((r for r in rows if "ISIN" in r and "Weighting" in r), None)
    if header is None:
        raise ValueError("constituent export has no ISIN/Weighting header")
    # Data rows carry a leading row number the header row lacks: index from the right.
    col = {name: header.index(name) - len(header) for name in ("Name", "ISIN", "Type of Security", "Weighting")}
    items: dict[str, dict[str, Any]] = {}
    for r in rows:
        if len(r) < len(header) or r is header:
            continue
        isin = r[col["ISIN"]]
        try:
            weight = float(r[col["Weighting"]]) * 100
        except ValueError:
            continue  # cash, futures ("N/A")
        # Nameless "equity" rows are the fund's cash parking (money market funds), not index members.
        if r[col["Type of Security"]] != "Aktien" or not ISIN_RE.fullmatch(isin) or r[col["Name"]] == "-":
            continue
        items.setdefault(isin, {"isin": isin, "name": r[col["Name"]], "weight_pct": round(weight, 4)})
    return sorted(items.values(), key=lambda i: -i["weight_pct"])


def build(name: str, fetch: Callable[[str], bytes] = http.request) -> dict[str, Any]:
    """Download the constituents of one index universe and write its JSON list."""
    if name not in SOURCES:
        raise ValueError(f"buildable universes: {list(SOURCES)}")
    url = SOURCE_URL.format(SOURCES[name])
    items = parse_constituents(fetch(url))
    if len(items) < MIN_ITEMS:
        raise ValueError(f"{name}: only {len(items)} constituents parsed from {url}; list not updated")
    data = {"name": name, "source": url, "built_at": now_iso(), "count": len(items), "items": items}
    DIR.mkdir(exist_ok=True)
    (DIR / f"{name}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return data
