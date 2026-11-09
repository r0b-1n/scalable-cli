import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from sc_research import universe

from .helpers import research

NS = 'xmlns:x="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
HEADER = ["Name", "ISIN", "Country", "Currency", "Exchange", "Type of Security", "Rating", "Primary Listing", "Industry Classification", "Weighting"]


def xlsx(rows: list[list[str]]) -> bytes:
    """Same shape as the Xtrackers export: one sheet, every cell a shared string."""
    strings = [cell for row in rows for cell in row]
    sst = "".join(f"<x:si><x:t>{s}</x:t></x:si>" for s in strings)
    it = iter(range(len(strings)))
    sheet = "".join("<x:row>" + "".join(f'<x:c t="s"><x:v>{next(it)}</x:v></x:c>' for _ in row) + "</x:row>" for row in rows)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<x:sst {NS}>{sst}</x:sst>")
        z.writestr("xl/worksheets/sheet2.xml", f"<x:worksheet {NS}><x:sheetData>{sheet}</x:sheetData></x:worksheet>")
    return buf.getvalue()


def stock(n: int, name: str, isin: str, weight: str, kind: str = "Aktien") -> list[str]:
    return [str(n), name, isin, "Deutschland", "EUR", "XETRA", kind, "-", "DAX Index", "Technologie", weight]


EXPORT = xlsx(
    [
        ["Disclaimer text"],
        HEADER,
        stock(1, "SIEMENS N AG", "DE0007236101", "0.10"),
        stock(2, "SAP", "DE0007164600", "0.12"),
        stock(3, "SAP", "DE0007164600", "0.01"),  # duplicate line
        stock(4, "-", "IE00BYQNZ507", "1.5E-09"),  # dust
        stock(5, "EURO", "_CURRENCYEUR", "N/A", "Cash"),
        stock(6, "DAX FUT DEC26", "___ADI2VB4H9", "N/A", "Future"),
    ]
)


class UniverseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(universe, "DIR", Path(tmp.name))
        patch.start()
        self.addCleanup(patch.stop)

    def test_parse_keeps_only_real_equities_by_weight(self):
        self.assertEqual(
            universe.parse_constituents(EXPORT),
            [
                {"isin": "DE0007164600", "name": "SAP", "weight_pct": 12.0},
                {"isin": "DE0007236101", "name": "SIEMENS N AG", "weight_pct": 10.0},
            ],
        )
        with self.assertRaises(ValueError):
            universe.parse_constituents(xlsx([["no header here"]]))

    def test_build_writes_list_and_research_reads_it(self):
        urls = []
        with mock.patch.object(universe, "MIN_ITEMS", 2):
            data = universe.build("dax40", fetch=lambda url: urls.append(url) or EXPORT)
        self.assertEqual((data["count"], urls), (2, [universe.SOURCE_URL.format("LU0274211480")]))
        self.assertEqual(research().universe("dax40"), ["DE0007164600", "DE0007236101"])

    def test_build_refuses_a_suspiciously_short_list(self):
        with self.assertRaises(ValueError):
            universe.build("dax40", fetch=lambda url: EXPORT)
        with self.assertRaises(ValueError):
            universe.load("dax40")  # nothing was written

    def test_unknown_or_unbuilt_universe(self):
        for name in ("everything", "sp500"):
            with self.assertRaises(ValueError):
                research().universe(name)
        with self.assertRaises(ValueError):
            universe.build("holdings")


if __name__ == "__main__":
    unittest.main()
