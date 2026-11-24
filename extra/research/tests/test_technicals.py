import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

from sc_research import charts, metrics
from sc_research import research as research_mod
from sc_research.providers import cboe

from .helpers import fixture, research
from .test_metrics import chart


def opt(kind, strike, gamma, oi, expiry="261218"):
    return {"option": f"TEST{expiry}{kind}{int(strike * 1000):08d}", "gamma": gamma, "open_interest": oi}


CHAIN = {
    "timestamp": "2026-11-09 15:00:00",
    "data": {
        "symbol": "TEST",
        "current_price": 100.0,
        "options": [
            opt("P", 90, 0.02, 500),
            opt("P", 95, 0.03, 100),
            opt("C", 100, 0.05, 200),
            opt("C", 110, 0.04, 1000),
            opt("C", 110, 0.01, 100, "270115"),
            opt("C", 200, 0.01, 9999),  # outside +-20% of spot
            opt("C", 105, 0.0, 500),  # no gamma
            opt("C", 100, 0.9, 9999, "261109"),  # expires on the quote day
        ],
    },
}


class Technicals(unittest.TestCase):
    def test_weekly_averages_need_enough_history(self):
        weekly = metrics.summarize(chart([100.0] * 60, step_days=7))  # 413 days
        self.assertEqual((weekly["sma_50w"], weekly["vs_sma_50w_pct"]), (100.0, 0.0))
        self.assertNotIn("sma_200w", weekly)
        self.assertIn("sma_200w", metrics.summarize(fixture("sc/chart_max.json")))

    def test_rolling_sma(self):
        pts = metrics.series(chart([1, 2, 3, 4, 5]))
        self.assertEqual([round(v, 2) for _, v in metrics.rolling_sma(pts, 2)], [2.0, 3.0, 4.0])

    def test_swings_and_fibonacci(self):
        pts = metrics.series(chart([100, 110, 120, 108, 100, 104, 115, 130, 124]))
        pivots = metrics.swings(pts, 10)
        self.assertEqual([(p["kind"], p["price"]) for p in pivots], [("low", 100), ("high", 120), ("low", 100), ("high", 130)])
        fib = metrics.fibonacci(pivots, 124)
        self.assertEqual(fib["swing"]["direction"], "up")
        self.assertEqual(fib["levels"]["0.500"], 115.0)
        self.assertEqual(fib["retraced_pct"], 20.0)
        self.assertEqual(metrics.swings(pts, 60), [])
        self.assertIsNone(metrics.fibonacci([], 1))

    def test_elliott_rules(self):
        def count(prices):
            return metrics.elliott([{"kind": "", "at": "", "price": p} for p in prices])

        self.assertTrue(count([100, 120, 110, 150, 135, 160])["valid"])
        overlap = count([100, 120, 110, 150, 115, 160])
        self.assertFalse(overlap["rules"]["wave4_no_overlap_with_wave1"])
        self.assertFalse(overlap["valid"])
        self.assertFalse(count([100, 120, 110, 125, 122, 150])["rules"]["wave3_not_shortest"])
        self.assertFalse(count([100, 120, 95, 150, 135, 160])["rules"]["wave2_holds_start_of_wave1"])
        self.assertEqual(count([160, 140, 150, 110, 125, 100])["direction"], "down")
        self.assertIsNone(count([1, 2, 3]))

    def test_gamma_exposure(self):
        gex = cboe.gamma_exposure(CHAIN)
        by_strike = {r["strike"]: r for r in gex["by_strike"]}
        self.assertEqual(set(by_strike), {90.0, 95.0, 100.0, 110.0})
        # gamma * OI * 100 * spot^2 * 1%
        self.assertEqual(by_strike[90.0]["net_gex"], -100_000)
        self.assertEqual(by_strike[110.0]["call_gex"], 410_000)
        self.assertEqual((gex["call_wall"], gex["put_wall"], gex["gamma_flip_approx"]), (110.0, 90.0, 110.0))
        self.assertEqual(gex["heatmap"]["expiries"], ["2026-12-18", "2027-01-15"])
        self.assertEqual(gex["heatmap"]["net_gex"][-1], [400_000, 10_000])
        with self.assertRaises(cboe.Unavailable):
            cboe.gamma_exposure({"data": {"current_price": 100, "options": []}})
        with self.assertRaises(cboe.Unavailable):
            cboe.option_chain("../etc")

    def test_charts_are_wellformed_svg(self):
        pts = metrics.series(fixture("sc/chart_max.json"))
        pivots = metrics.swings(pts, 8)
        price = charts.price_chart("A <&> B", pts, {"50 WMA": metrics.rolling_sma(pts, 350)}, {"Fib 0.5": pts[-1][1]}, pivots)
        heat = charts.gamma_heatmap("TEST", cboe.gamma_exposure(CHAIN))
        for svg in (price, heat):
            self.assertTrue(ElementTree.fromstring(svg).tag.endswith("svg"))
        self.assertIn("polyline", price)
        self.assertIn("#dc2626", heat)


class ResearchTechnicals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"SC_RESEARCH_DATA_DIR": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.dir = Path(tmp.name)

    def test_technical_analysis_writes_chart(self):
        out = research().technical_analysis("us0378331005")["sections"]["technicals"]
        self.assertEqual(out["status"], "ok")
        self.assertTrue(out["derived"])
        self.assertIn("sma_200w", out["data"])
        self.assertEqual(Path(out["data"]["chart_file"]), self.dir / "charts" / "US0378331005-max.svg")
        self.assertTrue(Path(out["data"]["chart_file"]).read_text(encoding="utf-8").startswith("<svg"))
        with self.assertRaises(ValueError):
            research().technical_analysis("US0378331005", swing_pct=0)

    def test_gamma_needs_a_us_listing(self):
        r = research()
        with mock.patch.object(r, "identity", return_value={"status": "ok", "data": {"us_listing": None}}):
            self.assertNotEqual(r.gamma_exposure("DE0007164600")["sections"]["gamma"]["status"], "ok")
        with (
            mock.patch.object(r, "identity", return_value={"status": "ok", "data": {"us_listing": {"ticker": "TEST"}}}),
            mock.patch.object(cboe, "option_chain", return_value=CHAIN) as chain,
        ):
            gamma = r.gamma_exposure("US0378331005")["sections"]["gamma"]
        chain.assert_called_once_with("TEST")
        self.assertEqual(gamma["data"]["call_wall"], 110.0)
        self.assertTrue(Path(gamma["data"]["chart_file"]).exists())

    def test_rank_counts_the_whole_universe_and_places_positions(self):
        r = research()
        isins = [f"US{n:09d}7" for n in range(250)]  # three slices of the screen
        with mock.patch.object(research_mod.ecb, "fx_rates", lambda c: research_mod.ecb.parse_fx(fixture("ecb_exr.csv"))):
            out = r.rank(isins, [isins[0], "DE0000000001"], max_share_eur=200.0)
        self.assertEqual((out["universe_size"], out["ranked"], out["with_trend_data"]), (250, 250, 250))
        self.assertEqual((len(out["leaders"]), out["keep_rank"]), (50, 150))
        self.assertEqual([x["rank"] for x in out["leaders"]], list(range(1, 51)))
        self.assertTrue(all(x["one_share_above_max_order"] for x in out["leaders"]))  # 231 USD a share, 200 EUR an order
        self.assertEqual(out["held"][1], {"isin": "DE0000000001", "rank": None})
        self.assertIsNotNone(out["held"][0]["rank"])
        self.assertIn(out["above_sma_200d_pct"], (0.0, 100.0))  # one fixture chart for every ISIN

    def test_correlation_uses_common_dates_and_needs_enough_of_them(self):
        day = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
        up = [(day + dt.timedelta(days=i), 100.0 * (1 + 0.01 * (i % 3))) for i in range(60)]
        same = [(t + dt.timedelta(hours=5), p * 2) for t, p in up]  # another exchange, another currency
        mirror = [(t, 1 / p) for t, p in up]
        self.assertAlmostEqual(metrics.correlation(up, same), 1.0)
        self.assertLess(metrics.correlation(up, mirror), -0.99)
        self.assertIsNone(metrics.correlation(up, same[:20]))
        self.assertIsNone(metrics.correlation(up, [(t, 5.0) for t, _ in up]))

    def test_screen(self):
        r = research()
        isins = ["US0378331005", "DE0007164600"]
        self.assertEqual(len(r.screen(isins, {})["passed"]), 2)
        self.assertEqual(set(r.screen(isins, {"min_return_1y_pct": 10_000})["return_1y_pct_of_scanned"]), set(isins))
        self.assertNotIn("one_share_above_max_order", r.screen(isins, {}))
        whole = r.screen(isins, {})
        self.assertEqual((whole["with_trend_data"], whole["above_sma_200d_count"] in (0, 2)), (2, True))  # both ISINs share one fixture chart
        self.assertEqual(set(whole["passed"][0]), {"isin", "name", "price", "currency", "metrics_1y", "max_drawdown_1y_pct"})
        with mock.patch.object(research_mod.ecb, "fx_rates", lambda c: research_mod.ecb.parse_fx(fixture("ecb_exr.csv"))):
            self.assertEqual(r.screen(isins, {}, 250.0)["one_share_above_max_order"], [])  # 231 USD is about 212 EUR
            self.assertEqual(r.screen(isins, {}, 200.0)["one_share_above_max_order"], isins)
        self.assertIn(r.screen(isins, {"min_return_1y_pct": 10_000})["above_sma_200d_pct_of_scanned"], (0, 50, 100))
        self.assertEqual(r.screen(isins, {"min_return_1y_pct": 10_000})["passed"], [])
        self.assertEqual(r.screen(["NOT-AN-ISIN"], {"max_rsi": 100})["no_data"], 1)
        with self.assertRaises(ValueError):
            r.screen(isins, {"made_up": 1})


if __name__ == "__main__":
    unittest.main()
