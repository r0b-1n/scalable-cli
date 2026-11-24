import asyncio
import os
import tempfile
import unittest
from unittest import mock

try:
    from mcp import Client

    from sc_research import server
except ImportError:  # the `mcp` extra is optional
    server = None

from sc_research import research as research_mod

from .helpers import FakeSc, fixture, research


@unittest.skipIf(server is None, "mcp extra not installed")
class Server(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fake = FakeSc()
        for patcher in (
            mock.patch.dict(os.environ, {"SC_RESEARCH_DATA_DIR": tmp.name}),
            mock.patch.object(server, "_research", research(self.fake)),
            mock.patch.object(server, "_journal", None),
            mock.patch.object(research_mod.ecb, "fx_rates", lambda c: research_mod.ecb.parse_fx(fixture("ecb_exr.csv"))),  # no network in tests
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def call(self, name, args=None):
        async def go():
            async with Client(server.mcp) as client:
                return await client.call_tool(name, args or {})

        return asyncio.run(go())

    def test_tools_are_read_only_and_described(self):
        async def go():
            async with Client(server.mcp) as client:
                return (await client.list_tools()).tools

        tools = asyncio.run(go())
        names = {t.name for t in tools}
        self.assertEqual(
            names,
            {
                "get_portfolio_snapshot",
                "get_security_dossier",
                "scan_securities",
                "search_securities",
                "get_market_context",
                "search_global_news",
                "preview_trade",
                "get_technical_analysis",
                "get_gamma_exposure",
                "list_strategies",
                "screen_universe",
                "rank_universe",
                "get_journal",
                "get_scorecard",
                "get_correlations",
                "record_rating",
                "propose_trade",
            },
        )
        for t in tools:
            self.assertTrue(t.description, t.name)
            # Only the two journal writers are not read-only, and nothing can confirm a trade.
            self.assertEqual(t.annotations.read_only_hint, t.name not in ("record_rating", "propose_trade"), t.name)
            self.assertNotIn("confirm", t.input_schema["properties"], t.name)

    def test_prompts(self):
        async def go():
            async with Client(server.mcp) as client:
                names = {p.name for p in (await client.list_prompts()).prompts}
                text = (await client.get_prompt("analyze_security", {"isin": "US0378331005"})).messages[0].content.text
                return names, text

        names, text = asyncio.run(go())
        self.assertEqual(names, {"analyze_security", "review_portfolio", "run_strategy"})
        self.assertIn("US0378331005", text)
        self.assertIn("phase 2", text)

    def test_snapshot(self):
        result = self.call("get_portfolio_snapshot")
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content["sections"]["holdings"]["status"], "ok")

    def test_errors_reach_the_model(self):
        result = self.call("preview_trade", {"side": "buy", "isin": "not-an-isin", "amount": "10"})
        self.assertTrue(result.is_error)
        self.assertIn("invalid ISIN", result.content[0].text)
        result = self.call("search_securities", {"query": "--help"})
        self.assertTrue(result.is_error)
        result = self.call("scan_securities", {"universe": "custom"})
        self.assertTrue(result.is_error)
        self.assertIn("isins", result.content[0].text)

    def test_strategy_run_writes_only_the_journal(self):
        sid, isin = "momentum-trend", "US0378331005"
        screened = self.call("screen_universe", {"strategy_id": sid, "limit": 5}).structured_content
        self.assertEqual((screened["scanned"], screened["next_offset"]), (5, 5))
        rating = self.call(
            "record_rating",
            {"strategy_id": sid, "isin": isin, "score": 4, "confidence": 0.6, "horizon": "3 months", "thesis": "trend intact", "kill_criteria": ["close below 200d"], "sources": ["metrics_1y"]},
        ).structured_content
        proposal = self.call("propose_trade", {"strategy_id": sid, "side": "buy", "isin": isin, "amount": "250", "rationale": "trend", "rating_id": rating["rating_id"]})
        self.assertEqual(proposal.structured_content["order_placed"], False)
        duplicate = self.call("propose_trade", {"strategy_id": sid, "side": "buy", "isin": isin, "amount": "250", "rationale": "again"})
        self.assertIn("open proposal", duplicate.content[0].text)
        for bad in ({"amount": "--confirm"}, {"strategy_id": "nope", "amount": "1"}, {"side": "sell", "amount": "1"}, {"amount": "200"}, {"amount": "250", "order_type": "limit", "limit_price": "200"}):  # 200 EUR is less than one share; limit orders cannot be executed yet
            result = self.call("propose_trade", {"strategy_id": sid, "side": "buy", "isin": "DE0007164600", "rationale": "x", **bad})
            self.assertTrue(result.is_error, bad)
        journal = self.call("get_journal", {"strategy_id": sid}).structured_content
        self.assertEqual(journal["proposals"][0]["status"], "pending")
        self.assertEqual(journal["ratings"][0]["thesis"], "trend intact")
        self.assertEqual(journal["orders"], [])
        ranking = self.call("rank_universe", {"strategy_id": sid}).structured_content
        self.assertEqual(ranking["ranked"], ranking["with_trend_data"])
        self.assertEqual(len(ranking["leaders"]), int(ranking["ranked"] * 0.2))
        self.assertEqual([x["rank"] for x in ranking["leaders"][:3]], [1, 2, 3])
        self.assertEqual((ranking["keep_rank"], ranking["held"]), (int(ranking["ranked"] * 0.6), []))  # nothing executed, nothing held
        moves = self.call("get_correlations", {"strategy_id": sid, "isin": isin, "also": ["DE0007164600", "NOT-AN-ISIN"]}).structured_content
        self.assertEqual(moves["correlations"], {"DE0007164600": 1.0, "NOT-AN-ISIN": None})  # the fixture has one chart for every ISIN
        card = self.call("get_scorecard", {"strategy_id": sid}).structured_content
        self.assertEqual(card["money"], [])  # nothing was executed
        self.assertEqual([(r["score"], r["ratings"], r["mean_return_pct"]) for r in card["ratings"]], [(4, 1, 0.0)])
        # Nothing but reads reached the broker CLI.
        self.assertFalse([c for c in self.fake.calls if "trade" in c or "--confirm" in c])

    def test_run_strategy_prompt(self):
        async def go():
            async with Client(server.mcp) as client:
                return (await client.get_prompt("run_strategy", {"strategy_id": "dividend"})).messages[0].content.text

        text = asyncio.run(go())
        self.assertIn("cannot place orders", text)
        self.assertIn("250", text)


if __name__ == "__main__":
    unittest.main()
