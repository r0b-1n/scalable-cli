import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sc_research import prices
from sc_research.http import HttpError, RateLimited
from sc_research.providers import yahoo

from .helpers import fixture

SAP, AAPL = "DE0007164600", "US0378331005"
TODAY = dt.date(2026, 11, 9)


class YahooParsing(unittest.TestCase):
    """Answers captured from Yahoo Finance (trimmed)."""

    def test_listing(self):
        self.assertEqual(yahoo.parse_listing(fixture("yahoo_search_sap.json")), {"symbol": "SAP.DE", "name": "SAP SE"})
        self.assertIsNone(yahoo.parse_listing({"quotes": [{"symbol": "X", "quoteType": "FUTURE"}]}))
        self.assertIsNone(yahoo.parse_listing({}))

    def test_history_uses_exchange_dates_and_drops_missing_closes(self):
        data = fixture("yahoo_chart_aapl.json")
        data["chart"]["result"][0]["indicators"]["quote"][0]["close"][1] = None
        out = yahoo.parse_history(data)
        self.assertEqual(out["currency"], "USD")
        self.assertEqual(out["history"][0], ["2026-11-02", 338.32])
        self.assertEqual(out["history"][-1], ["2026-11-09", 350.69])
        self.assertEqual(len(out["history"]), 5)

    def test_unexpected_answer(self):
        with self.assertRaises(HttpError):
            yahoo.parse_history({"chart": {"result": None, "error": {"code": "Not Found"}}})


class WhatIf(unittest.TestCase):
    def test_last_closes_drift_to_the_new_level_and_the_real_file_is_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "prices.json", Path(tmp) / "crash.json"
            history = lambda: [[f"2026-01-{d:02d}", 100.0] for d in range(1, 11)]  # noqa: E731
            source.write_text(json.dumps({"source": "test", "items": {"A": {"history": history()}, "B": {"history": history()}}}), encoding="utf-8")
            result = prices.what_if(source, out, {"*": -20, "B": 10}, days=4)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual((result["changed"], [row[1] for row in doc["items"]["A"]["history"][-5:]]), (2, [100.0, 95.0, 90.0, 85.0, 80.0]))
            self.assertEqual(doc["items"]["B"]["history"][-1][1], 110.0)
            self.assertEqual(json.loads(source.read_text(encoding="utf-8"))["items"]["A"]["history"][-1][1], 100.0)
            for bad in ((source, {"*": -20}), (out, {"C": 5})):
                with self.assertRaises(ValueError):
                    prices.what_if(source, bad[0], bad[1])


class Sync(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sub" / "prices.json"
        self.listings = {SAP: {"symbol": "SAP.DE", "name": "SAP SE"}, AAPL: {"symbol": "AAPL", "name": "Apple Inc."}}
        self.histories = {s: {"currency": c, "history": [["2026-11-06", 10.0]]} for s, c in (("SAP.DE", "EUR"), ("AAPL", "USD"))}
        self.calls: list[str] = []
        for name, fn in (("listing", self._listing), ("history", self._history)):
            patch = mock.patch.object(yahoo, name, fn)
            patch.start()
            self.addCleanup(patch.stop)

    def _listing(self, isin):
        self.calls.append(isin)
        return self.listings.get(isin)

    def _history(self, symbol):
        self.calls.append(symbol)
        result = self.histories[symbol]
        if isinstance(result, Exception):
            raise result
        return result

    def items(self):
        return json.loads(self.path.read_text(encoding="utf-8"))["items"]

    def test_writes_the_file_the_mock_reads(self):
        out = prices.sync([SAP, AAPL, SAP], self.path, today=TODAY)
        self.assertEqual((out["synced"], out["skipped"], out["failed"], out["stopped"]), (2, 0, [], None))
        self.assertEqual(self.items()[AAPL], {"name": "Apple Inc.", "symbol": "AAPL", "synced": "2026-11-09", "currency": "USD", "history": [["2026-11-06", 10.0]]})

    def test_same_day_is_skipped_and_next_day_reuses_the_symbol(self):
        prices.sync([SAP], self.path, today=TODAY)
        self.calls.clear()
        self.assertEqual(prices.sync([SAP], self.path, today=TODAY)["skipped"], 1)
        self.assertEqual(self.calls, [])
        prices.sync([SAP], self.path, today=TODAY + dt.timedelta(days=1))
        self.assertEqual(self.calls, ["SAP.DE"])  # no second lookup

    def test_failures_keep_the_old_history(self):
        prices.sync([SAP], self.path, today=TODAY)
        self.histories["SAP.DE"] = HttpError("u", 500, "boom")
        self.histories["AAPL"] = {"currency": "GBp", "history": [["2026-11-06", 1.0]]}
        out = prices.sync([SAP, AAPL, "XX0000000000"], self.path, today=TODAY + dt.timedelta(days=1))
        self.assertEqual([f["isin"] for f in out["failed"]], [SAP, AAPL, "XX0000000000"])
        self.assertEqual(list(self.items()), [SAP])
        self.assertEqual(self.items()[SAP]["synced"], "2026-11-09")

    def test_rate_limit_stops_but_saves(self):
        self.histories["AAPL"] = RateLimited("u", 429, "slow down")
        out = prices.sync([SAP, AAPL, "XX0000000000"], self.path, today=TODAY)
        self.assertIn("rate limited", out["stopped"])
        self.assertEqual(list(self.items()), [SAP])
        self.assertNotIn("XX0000000000", self.calls)


if __name__ == "__main__":
    unittest.main()
