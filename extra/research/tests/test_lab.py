"""The replay lab: worlds are reproducible, the replay cannot see the future and keeps the limits."""

from __future__ import annotations

import unittest

from sc_lab import world
from sc_lab.backtest import Lens, run
from sc_lab.policy import BASELINE, VARIANTS, Policy


class Greedy:
    """Buys everything it can and sells every position on the next decision."""

    every, max_buys = 1, 99

    def entries(self, v):
        return [isin for isin in v.world.securities if isin not in v.positions]

    def exits(self, v):
        return [(isin, "test") for isin in v.positions]


class Hold(Greedy):
    def exits(self, v):
        return []


class WorldTest(unittest.TestCase):
    def test_synthetic_world_is_reproducible_and_seeded(self) -> None:
        a, b, c = world.synthetic("crash_v", 1), world.synthetic("crash_v", 1), world.synthetic("crash_v", 2)
        isin = next(iter(a.securities))
        self.assertEqual(a.securities[isin].closes, b.securities[isin].closes)
        self.assertNotEqual(a.securities[isin].closes, c.securities[isin].closes)
        self.assertEqual(len(a.days), len(a.securities[isin].closes))

    def test_every_scenario_builds_with_fundamentals(self) -> None:
        for name in world.SCENARIOS:
            w = world.synthetic(name, 1)
            isin = next(iter(w.securities))
            self.assertIn("free_cash_flow_ttm", w.facts_at(isin, len(w.days) - 1), name)

    def test_adjust_scales_back_an_unadjusted_split_and_drops_absurd_dividends(self) -> None:
        history = [["2020-01-01", 100.0], ["2020-01-02", 102.0], ["2020-01-03", 51.5], ["2020-01-06", 52.0]]
        closes, dividends = world.adjust(history, [["2020-01-02", 2.0], ["2020-01-06", 40.0]])
        self.assertAlmostEqual(closes[0][1] / closes[1][1], 100 / 102, places=5)
        self.assertLess(abs(closes[2][1] / closes[1][1] - 1), 0.05)
        self.assertEqual(len(dividends), 1)


class ReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.world = world.synthetic("sideways", 1)
        cls.lens = Lens(cls.world)
        cls.span = (cls.world.start, cls.world.start + 120)

    def test_snapshot_ignores_later_prices(self) -> None:
        isin = next(iter(self.world.securities))
        day = self.world.start + 10
        before = Lens(self.world).snapshot(isin, day)
        changed = world.synthetic("sideways", 1)
        closes = changed.securities[isin].closes
        closes[day + 1 :] = [c * 3 for c in closes[day + 1 :]]
        self.assertEqual(before, Lens(changed).snapshot(isin, day))

    def test_limits_bound_what_a_greedy_policy_can_do(self) -> None:
        days = self.span[1] - self.span[0] + 1
        result = run(self.lens, Hold(), *self.span, budget=100_000)
        self.assertLessEqual(result["buys"], 2 * days)  # two orders a day
        self.assertLessEqual(result["buys"] * 250, 1500 * (days // 5 + 1))  # 1500 EUR a week
        self.assertEqual(result["sells"], 0)

    def test_budget_bounds_exposure(self) -> None:
        result = run(self.lens, Hold(), *self.span, budget=400)
        self.assertGreater(result["buys"], 0)
        self.assertLessEqual(result["exposure_pct"], 100)

    def test_sell_delay_keeps_positions_longer(self) -> None:
        fast = run(self.lens, Greedy(), *self.span, budget=2000, sell_delay=0)
        slow = run(self.lens, Greedy(), *self.span, budget=2000, sell_delay=5)
        self.assertLess(fast["median_hold_days"], slow["median_hold_days"])
        self.assertGreater(fast["fees_eur"], 0)

    def test_every_strategy_replays_in_both_versions(self) -> None:
        for variant, params in VARIANTS.items():
            for strategy in BASELINE:
                policy = Policy(strategy, **params.get(strategy, {}))
                result = run(self.lens, policy, *self.span, budget=policy.budget)
                self.assertEqual(result["days"], 121, (variant, strategy))
                self.assertGreaterEqual(result["buys"], result["sells"])

    def test_the_shipped_momentum_playbook_trades_less_than_the_first_one(self) -> None:
        v1 = run(self.lens, Policy("momentum-trend", **VARIANTS["v1"]["momentum-trend"]), *self.span, budget=2000)
        v2 = run(self.lens, Policy("momentum-trend"), *self.span, budget=2000)
        self.assertLess(v2["buys"], v1["buys"])


if __name__ == "__main__":
    unittest.main()
