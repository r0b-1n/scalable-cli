"""The replay lab: worlds are reproducible, the replay cannot see the future and keeps the limits."""

from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sc_lab import data, world
from sc_lab.backtest import Lens, run
from sc_lab.candidates import BY_SLOT, CANDIDATES
from sc_lab.cli import calendar, leaderboard, monkeys, pivot, scoreboard, starts, walk_forward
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
        self.assertEqual(a.days[-1], world.LAST_DAY)  # not today: a replay gives the same numbers on any day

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

    def test_slippage_costs_on_every_fill(self) -> None:
        free = run(self.lens, Greedy(), *self.span, budget=2000)
        costly = run(self.lens, Greedy(), *self.span, budget=2000, slippage_pct=0.5)
        self.assertLess(costly["return_pct"], free["return_pct"])
        self.assertEqual(run(self.lens, Greedy(), *self.span, budget=2000, slippage_pct=0.0), free)
        held, held_costly = run(self.lens, Hold(), *self.span, budget=2000), run(self.lens, Hold(), *self.span, budget=2000, slippage_pct=1.0)
        self.assertEqual(held["sells"], 0)
        self.assertLess(held_costly["return_pct"], held["return_pct"] - 1.0)  # paid on the way in and marked for the way out

    def test_every_strategy_replays_in_both_versions(self) -> None:
        for variant, params in VARIANTS.items():
            for strategy in BASELINE:
                policy = Policy(strategy, **params.get(strategy, {}))
                result = run(self.lens, policy, *self.span, budget=policy.budget)
                self.assertEqual(result["days"], 121, (variant, strategy))
                self.assertGreaterEqual(result["buys"], result["sells"])

    def test_the_shipped_momentum_playbook_trades_less_than_the_first_one(self) -> None:
        v1 = run(self.lens, Policy("momentum-trend", **VARIANTS["v1"]["momentum-trend"]), *self.span, budget=2000)
        v3 = run(self.lens, Policy("momentum-trend"), *self.span, budget=2000)
        self.assertLess(v3["buys"], v1["buys"])

    def test_rank_exit_sells_what_fell_out_of_the_leaders(self) -> None:
        loose = run(self.lens, Policy("momentum-trend", regime=None, exit_rank_pct=95), *self.span, budget=2000)
        tight = run(self.lens, Policy("momentum-trend", regime=None, exit_rank_pct=25), *self.span, budget=2000)
        self.assertGreater(tight["sells"], loose["sells"])
        self.assertIn("no longer among the leaders", tight["exits"])

    def test_parked_cash_follows_the_index_and_compounding_lifts_the_budget_cap(self) -> None:
        class Idle(Hold):
            def entries(self, v):
                return []

        parked = run(self.lens, Idle(), *self.span, budget=2000, park="index")
        self.assertAlmostEqual(parked["return_pct"], parked["benchmark_pct"], places=1)
        fixed = run(self.lens, Hold(), *self.span, budget=300)
        grown = run(self.lens, Hold(), *self.span, budget=300, compound=True)
        self.assertGreaterEqual(grown["buys"], fixed["buys"])
        reinvested = run(self.lens, Greedy(), *self.span, budget=2000, compound="budget")
        self.assertGreater(reinvested["buys"], 0)


class TournamentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.world = world.synthetic("crash_v", 1)
        cls.lens = Lens(cls.world)
        cls.span = (cls.world.start, len(cls.world.days) - 1)

    def play(self, name: str, **changes) -> dict:
        return run(self.lens, Policy("momentum-trend", **{**CANDIDATES[name], **changes}), *self.span, budget=2000)

    def test_every_candidate_replays(self) -> None:
        for slot, candidates in BY_SLOT.items():
            for name, params in candidates.items():
                policy = Policy(slot, **params)
                result = run(self.lens, policy, *self.span, budget=policy.budget)
                self.assertGreaterEqual(result["buys"], result["sells"], name)
                self.assertIn("sharpe", result)

    def test_market_exit_sells_when_the_market_breaks(self) -> None:
        self.assertIn("market below its 200-day average", self.play("leaders_flee")["exits"])
        self.assertNotIn("market below its 200-day average", self.play("leaders_12m")["exits"])

    def test_a_random_control_can_be_drawn_again(self) -> None:
        usual = self.play("control_random_hold")
        self.assertEqual(usual, self.play("control_random_hold", draw=None))
        self.assertNotEqual(self.play("control_random_hold", draw=1)["return_pct"], self.play("control_random_hold", draw=2)["return_pct"])
        rows = [{"variant": f"draw {k}", "cagr_pct": float(k), "sharpe": k / 10} for k in range(1, 21)] + [{"variant": "rule", "cagr_pct": 15.5, "sharpe": 0.35}]
        lines = monkeys({"a": rows}).splitlines()
        self.assertEqual(lines[2], "| random draws | 10.5 (2.0 to 19.0) / 1.05 |")
        self.assertEqual(lines[3], "| rule | 15.5 / 0.35 (15, 3 of 20) |")
        self.assertEqual(len(lines), 4)  # no yardsticks in these rows, so no lines for them
        held = monkeys({"a": [{**r, "days": 252, "sp500_pct": 9.5} for r in rows]}).splitlines()
        self.assertEqual(held[4:], ["| S&P 500, held | 9.5 (9 of 20) |"])
        by_start = starts({"2008": {"a": rows}, "2011": {"a": rows + [{"variant": "other", "cagr_pct": 0.0, "sharpe": 9.0}]}}).splitlines()
        self.assertEqual(by_start[2:], ["| 2008 | rule | 15, 3 |", "| 2011 | rule | 15, 3 |", "|  | other | 0, 20 |"])

    def test_the_rank_exit_can_spare_the_winners(self) -> None:
        all_of_them, losers = self.play("leaders_no_filter"), self.play("leaders_no_filter", exit_rank_max_gain_pct=0)
        never = self.play("leaders_no_filter", exit_rank_max_gain_pct=-100)  # nothing has lost that much
        reason = "no longer among the leaders"
        self.assertGreater(all_of_them["exits"][reason], losers["exits"].get(reason, 0))
        self.assertGreater(losers["exits"].get(reason, 0), 0)
        self.assertEqual(never["exits"].get(reason, 0), 0)

    def test_the_very_top_can_be_left_out_and_the_calendar_can_be_the_filter(self) -> None:
        from sc_lab.backtest import View

        view = View(self.lens, self.world.start + 50, {}, {}, set())
        usual = list(Policy("momentum-trend", **CANDIDATES["leaders_no_filter"]).entries(view))
        skipped = list(Policy("momentum-trend", **{**CANDIDATES["leaders_no_filter"], "skip_top_pct": 5, "entry_rank_pct": 25}).entries(view))
        self.assertTrue(usual and skipped)
        self.assertNotIn(usual[0], skipped)  # the strongest of all is one of the skipped
        winter = Policy("momentum-trend", **CANDIDATES["leaders_winter"])
        months = {self.world.days[d].month for d in range(self.world.start, len(self.world.days)) if list(winter.entries(View(self.lens, d, {}, {}, set())))}
        self.assertTrue(months and months <= {11, 12, 1, 2, 3, 4})

    def test_the_loss_brake_sells_everything_and_pauses(self) -> None:
        plain, braked = self.play("leaders_no_filter"), self.play("leaders_no_filter", brake_drawdown_pct=5, brake_pause_runs=6)
        self.assertNotIn("loss brake", plain["exits"])
        self.assertGreater(braked["exits"].get("loss brake", 0), 0)
        self.assertLess(braked["exposure_pct"], plain["exposure_pct"])  # the pause keeps it out for a while

    def test_a_market_exit_can_wait_for_the_signal_to_last(self) -> None:
        at_once = self.play("flee_world")["exits"].get("market below its 200-day average", 0)
        patient = self.play("flee_world_after4")["exits"].get("market below its 200-day average", 0)
        never = self.play("flee_world", market_exit_after_runs=10_000)["exits"].get("market below its 200-day average", 0)
        self.assertGreater(at_once, 0)
        self.assertLessEqual(patient, at_once)
        self.assertEqual(never, 0)

    def test_holding_period_and_profit_target_close_positions(self) -> None:
        self.assertIn("20 days passed", self.play("dip_20d")["exits"])
        self.assertIn("profit target", self.play("dip_target", take_profit_pct=2)["exits"])

    def test_review_rhythm_does_not_depend_on_the_day_the_replay_starts(self) -> None:
        params = {**CANDIDATES["leaders_12m"], "every": 5, "exit_every": 2, "regime": None}
        sells = [run(self.lens, Policy("momentum-trend", **params), self.span[0] + shift, self.span[1], budget=2000)["sells"] for shift in range(5)]
        self.assertTrue(all(sells), sells)  # reviews happen whatever weekday the replay starts on

    def test_positions_can_be_reviewed_less_often_than_buys_are_made(self) -> None:
        daily = self.play("flee_world_daily")
        patient = self.play("flee_world_buy_daily")
        self.assertLess(patient["sells"], daily["sells"])
        self.assertGreater(patient["buys"], 0)

    def test_any_leader_differs_by_seed_and_stays_within_the_leaders(self) -> None:
        one, two = self.play("leaders_any_1"), self.play("leaders_any_2")
        self.assertEqual(one, self.play("leaders_any_1"))
        self.assertNotEqual(one["return_pct"], two["return_pct"])
        self.assertIn("no longer among the leaders", one["exits"])  # the rank still decides what is sold

    def test_correlated_leaders_are_skipped(self) -> None:
        from sc_lab.backtest import View
        from sc_lab.policy import _correlation

        a, b = sorted(self.world.securities)[:2]
        view = View(self.lens, self.world.start + 50, {}, {}, set())
        self.assertAlmostEqual(_correlation(view, a, a), 1.0)
        self.assertEqual(_correlation(view, a, b), _correlation(view, b, a))
        self.assertLess(abs(_correlation(view, a, b)), 1.0)
        strict = self.play("leaders_12m", max_correlation=-1.0)  # nothing is uncorrelated enough for a second position
        self.assertLessEqual(strict["open"], 1)

    def test_volatile_securities_get_smaller_orders(self) -> None:
        from sc_lab.backtest import View

        view = View(self.lens, self.world.start + 50, {}, {}, set())
        isin = max(self.world.securities, key=lambda i: view.m(i)["volatility_annualized_pct"])
        vol = view.m(isin)["volatility_annualized_pct"]
        self.assertEqual(Policy("momentum-trend").size(view, isin), 1.0)
        self.assertAlmostEqual(Policy("momentum-trend", target_volatility_pct=vol / 2).size(view, isin), 0.5)
        self.assertEqual(Policy("momentum-trend", target_volatility_pct=vol * 2).size(view, isin), 1.0)

    def test_random_control_ignores_prices_and_is_reproducible(self) -> None:
        self.assertEqual(self.play("control_random_hold"), self.play("control_random_hold"))
        self.assertNotIn("no longer among the leaders", self.play("control_random_hold")["exits"])  # only bad news sells

    def test_subset_keeps_metrics_and_narrows_the_universe(self) -> None:
        isins = sorted(self.world.securities)[:10]
        part = self.lens.subset(isins)
        self.assertEqual(part.snapshot(isins[0], self.world.start), self.lens.snapshot(isins[0], self.world.start))
        self.assertEqual(len(part.world.securities), 10)
        self.assertNotEqual(part.index, self.lens.index)

    def test_leaderboard_ranks_by_the_tuning_window(self) -> None:
        def row(variant, phase, cagr, sample=None):
            return {"variant": variant, "kind": "real", "phase": phase, "sample": sample, "cagr_pct": cagr, "max_drawdown_pct": -10.0, "return_pct": 50.0,
                    "sp500_pct": 40.0, "sp500_drawdown_pct": -5.0, "benchmark_pct": 60.0, "benchmark_drawdown_pct": -5.0, "sharpe": 1.0, "days": 252}  # fmt: skip

        rows = [row("a", "tune_2005_15", 5.0), row("b", "tune_2005_15", 9.0), row("b", "check_2016_25", 1.0), row("b", "two_decades_2005_25", 7.0, sample=1)]
        lines = leaderboard(rows).splitlines()
        self.assertTrue(lines[2].startswith("| b | 9.0 / -10 | 1.0 / -10 | 7.0 | 7.0 | 1/1 | 0/1 |"))
        self.assertTrue(lines[3].startswith("| a | 5.0 / -10 | – |"))
        self.assertIn("hold the S&P 500", lines[5])
        for r in rows:  # histories fetched without the benchmarks
            del r["sp500_pct"], r["sp500_drawdown_pct"]
        self.assertIn("| 7.0 | 7.0 | – | 0/1 |", leaderboard(rows).splitlines()[2])


class PivotTest(unittest.TestCase):
    def test_strategies_become_columns_and_idle_ones_a_dash(self) -> None:
        def row(strategy, ret, buys, seed):
            return {"kind": "synthetic", "phase": "bull", "variant": "v3", "seed": seed, "strategy": strategy, "return_pct": ret, "max_drawdown_pct": -10.0,
                    "benchmark_pct": 20.0, "benchmark_drawdown_pct": -5.0, "buys": buys}  # fmt: skip

        lines = pivot([row("a", 10.0, 3, 1), row("a", 30.0, 3, 2), row("b", 0.0, 0, 1), row("b", 0.0, 0, 2)]).splitlines()
        self.assertEqual(lines[0], "| phase | index | S&P 500 | MSCI World | a | b |")
        self.assertEqual(lines[2], "| bull | +20 / -5 | – | – | +20 / -10 | – |")


class CalendarTest(unittest.TestCase):
    def test_years_are_lines_and_the_s_and_p_is_the_yardstick(self) -> None:
        def row(strategy, yearly, buys=1):
            return {"kind": "real", "phase": "p", "variant": "v4", "strategy": strategy, "buys": buys, "yearly_pct": yearly,
                    "benchmark_yearly_pct": {"2020": 5.0, "2021": -10.0}, "sp500_yearly_pct": {"2020": 10.0, "2021": 20.0}}  # fmt: skip

        text = calendar([row("a", {"2020": 30.0, "2021": -5.0}), row("idle", {"2020": 0.0, "2021": 0.0}, buys=0)])
        self.assertIn("| year | index | S&P 500 | a |", text)
        self.assertIn("| 2021 | -10 | +20 | -5 |", text)
        self.assertIn("| **worst year** | -10 | +10 | -5 |", text)
        both = calendar([row("a", {"2020": 30.0, "2021": -5.0}), row("b", {"2020": 10.0, "2021": 15.0})])
        self.assertIn("| year | index | S&P 500 | a | b | together |", both)
        self.assertIn("| 2021 | -10 | +20 | -5 | +15 | +5 |", both)
        self.assertIn("| **% a year** |", both)
        self.assertIn("| **years ahead of the S&P 500** (of 2) | 0 | – | 1 |", text)


class ScoreboardTest(unittest.TestCase):
    def test_every_universe_is_judged_against_its_own_control(self) -> None:
        def rows(rule, control):
            def row(variant, cagr, sharpe, sample):
                return {"variant": variant, "sample": sample, "cagr_pct": cagr, "max_drawdown_pct": -20.0, "sharpe": sharpe, "return_pct": cagr * 10, "benchmark_pct": 100.0}
            return [row("rule", rule[0], rule[1], k) for k in (1, 2)] + [row("control_random_hold", control[0], control[1], k) for k in (1, 2)]

        lines = scoreboard({"a": rows((12.0, 1.0), (8.0, 0.5)), "b": rows((6.0, 0.9), (9.0, 0.7))}).splitlines()
        self.assertEqual(lines[0], "| rule | a | b | more return than the control in | more return per risk in |")
        self.assertEqual(lines[2], "| rule | 12.0 / -20 / 1.00 (2/2) | 6.0 / -20 / 0.90 (0/2) | 1 of 2 | 2 of 2 |")
        self.assertTrue(lines[3].endswith("| – | – |"))  # the control comes last
        swapped = scoreboard({"a": rows((6.0, 0.4), (8.0, 0.5))[::-1]}).splitlines()
        self.assertTrue(swapped[2].startswith("| rule |") and swapped[3].startswith("| control_random_hold |"))


class WalkForwardTest(unittest.TestCase):
    def test_follows_the_best_record_and_ranks_the_result(self) -> None:
        index = {str(y): 5.0 for y in range(2001, 2007)}
        steady = {"variant": "steady", "yearly_pct": {y: 10.0 for y in index}, "benchmark_yearly_pct": index}
        fading = {"variant": "fading", "yearly_pct": {**{y: 30.0 for y in index}, "2005": -50.0, "2006": -50.0}, "benchmark_yearly_pct": index}
        text = walk_forward([steady, fading], [2])
        self.assertIn("| 2003 | fading | 30.0 |", text)
        self.assertIn("| 2005 | fading | -50.0 |", text)  # the record still looked best
        self.assertIn("| 2006 | steady | 10.0 |", text)
        self.assertIn("rank 2 of 2", text)
        self.assertIn("the index of the universe: 5.0", text)

    def test_replay_reports_calendar_years_that_compound_to_the_total(self) -> None:
        w = world.synthetic("bull", 1)
        result = run(Lens(w), Hold(), w.start, len(w.days) - 1, budget=2000)
        total = 1.0
        for pct in result["yearly_pct"].values():
            total *= 1 + pct / 100
        self.assertAlmostEqual((total - 1) * 100, result["return_pct"], places=0)
        self.assertEqual(list(result["yearly_pct"]), sorted(result["yearly_pct"]))
        self.assertEqual(set(result["yearly_pct"]), set(result["benchmark_yearly_pct"]))

    def test_universes_are_replayed_together(self) -> None:
        history = [[f"2020-01-{d:02d}", 10.0 + d] for d in range(1, 29)]
        with tempfile.TemporaryDirectory() as tmp:
            for name, isin in (("a", "DE0000000001"), ("b", "US0000000002")):
                Path(tmp, f"{name}.json").write_text(json.dumps({"items": {isin: {"name": name, "history": history}}}), encoding="utf-8")
            w = world.load_real(Path(tmp, "a.json"), Path(tmp, "b.json"))
        self.assertEqual(sorted(w.securities), ["DE0000000001", "US0000000002"])


class ReportsTest(unittest.TestCase):
    RAW = {"timeseries": {"result": [
        {"meta": {"type": ["annualTotalRevenue"]}, "annualTotalRevenue": [
            {"asOfDate": "2022-12-31", "currencyCode": "EUR", "reportedValue": {"raw": 1000e6}},
            {"asOfDate": "2023-12-31", "currencyCode": "EUR", "reportedValue": {"raw": 1100e6}}, None]},
        {"meta": {"type": ["annualCashDividendsPaid"]}, "annualCashDividendsPaid": [
            {"asOfDate": "2023-12-31", "currencyCode": "EUR", "reportedValue": {"raw": -50e6}}]},
        {"meta": {"type": ["annualSomethingElse"]}, "annualSomethingElse": [{"asOfDate": "2023-12-31", "reportedValue": {"raw": 1}}]},
    ]}}  # fmt: skip

    def test_annual_reports_are_parsed_oldest_first_and_dividends_made_positive(self) -> None:
        from sc_research.providers import yahoo

        reports = yahoo.parse_fundamentals(self.RAW)
        self.assertEqual([r["as_of"] for r in reports], ["2022-12-31", "2023-12-31"])
        self.assertEqual((reports[1]["revenue"], reports[1]["dividends_paid"], reports[1]["currency"]), (1100e6, 50e6, "EUR"))
        self.assertNotIn("dividends_paid", reports[0])
        self.assertIsNone(yahoo.summary(reports[:1]))
        import datetime as dt

        self.assertEqual(yahoo.summary(reports)["revenue_growth_yoy_pct"], 10.0)
        caveats = yahoo.summary(reports, today=dt.date(2026, 11, 24))["caveats"]
        self.assertTrue(caveats[0].startswith("the latest report lacks: "))
        self.assertNotIn("operating_income", caveats[0])  # banks report none; that is not a gap
        self.assertTrue(any("days old" in c for c in caveats))
        full = {k: 1.0 for k in yahoo.FUNDAMENTALS.values()}
        fine = yahoo.summary([{"as_of": "2024-12-31", **full}, {"as_of": "2025-12-31", **full}], today=dt.date(2026, 3, 1))
        self.assertEqual(fine["caveats"], [])
        holed = yahoo.summary([{"as_of": "2023-12-31", **full}, {"as_of": "2024-12-31", "eps": 1.0}, {"as_of": "2025-12-31", **full, "revenue": 1.21}], today=dt.date(2026, 3, 1))
        self.assertEqual((holed["compared_with"], holed["revenue_growth_yoy_pct"]), ("2023-12-31", 10.0))  # 21 % over two years
        self.assertTrue(any("incomplete" in c for c in holed["caveats"]))
        special = yahoo.summary([{"as_of": "2024-12-31", **full}, {"as_of": "2025-12-31", **full, "dividends_paid": 2.0}], today=dt.date(2026, 3, 1))
        self.assertTrue(any("1.5 times" in c for c in special["caveats"]))
        bank = [{"as_of": "2023-12-31", "revenue": 10.0}, {"as_of": "2024-12-31", "revenue": 12.0, "net_income": 4.0, "free_cash_flow": -3.0, "dividends_paid": 2.0, "total_debt": 9.0, "cash": 1.0}]
        latest = yahoo.summary(bank)
        self.assertEqual((latest["dividends_of_net_income_pct"], latest["dividends_of_free_cash_flow_pct"], latest["net_debt"], latest["net_debt_to_free_cash_flow_years"]), (50.0, None, 8.0, None))

    def test_a_report_counts_only_once_it_is_public_and_needs_a_year_before(self) -> None:
        full = {"operating_income": 220e6, "net_income": 150e6, "free_cash_flow": 120e6, "eps": 1.5, "shares": 100e6, "total_debt": 300e6, "cash": 100e6, "dividends_paid": 50e6}
        reports = [{"as_of": "2022-12-31", "revenue": 1000e6}, {"as_of": "2023-12-31", "revenue": 1100e6, **full}, {"as_of": "2024-12-31", "revenue": 900e6}]
        days = [f"2024-{m:02d}-{d:02d}" for m in (3, 4) for d in range(1, 29)]
        ((at, facts),) = world.facts_from_reports(reports, days)  # 2022 has no year before, 2024 lacks figures
        self.assertEqual(days[at], "2024-04-01")  # the first day on or after 30 March, 90 days after the balance sheet date
        self.assertEqual((facts["revenue_growth_yoy_pct"], facts["operating_margin_pct"], facts["net_debt"], facts["dividend_per_share"]), (10.0, 20.0, 200.0, 0.5))
        self.assertEqual((facts["free_cash_flow_ttm"], facts["shares_outstanding_m"], facts["quarters_of_shrinking_revenue"]), (120.0, 100.0, 0))
        self.assertFalse(facts["financial"])
        bank = {k: v for k, v in full.items() if k not in ("operating_income", "free_cash_flow")}
        ((_, facts),) = world.facts_from_reports([reports[0], {"as_of": "2023-12-31", "revenue": 1100e6, **bank}], days)
        self.assertEqual((facts["financial"], facts["operating_margin_pct"], facts["eps_ttm"]), (True, None, 1.5))


class BenchmarkTest(unittest.TestCase):
    def test_a_security_is_seen_only_from_the_day_it_joined_its_index(self) -> None:
        from sc_lab.backtest import View

        text = 'x\n{| class="wikitable" id="constituents"\n|-\n!Symbol\n|-\n|| {{NyseSymbol|BRK.B}}\n|| [[Berkshire]]\n|| 2010-02-16\n|| 0001067983\n|-\n|| {{NasdaqSymbol|AAA}}\n|| [[A]]\n|| 1957-03-04\n|}\n2020-01-01 {{NyseSymbol|ZZZ}}'
        self.assertEqual(data.sp500_members(text), {"BRK.B": "2010-02-16", "AAA": "1957-03-04"})
        german = "x\n|-\n| [[Adidas]]\n|ADS|| Sportartikel || 1,49 || {{DatumZelle|1998-06-22|style=text-align:center}} || [[Herzogenaurach]]\n|-\n| [[Text]]\n| no symbol || {{DatumZelle|2001-01-01}}"
        self.assertEqual(data.dax_members(german), {"ADS": "1998-06-22"})
        french = "x\n! Entrée dans l'indice\n|-\n| [[Accor]]\n| AC\n| [[Hôtellerie]]\n|0,42\n| {{date|31|décembre|1987}}<ref>Retrait du {{date|21 septembre 2020}}</ref>\n|-\n| [[Euronext]]\n| ENX\n| {{date|1er|août|2025}}\n|}\n| ZZ\n| {{date|1|mai|2001}}"
        self.assertEqual(data.cac_members(french), {"AC": "1987-12-31", "ENX": "2025-08-01"})
        days = [(dt.date(2020, 1, 1) + dt.timedelta(days=i)).isoformat() for i in range(400)]
        history = [[day, 100.0 + i] for i, day in enumerate(days)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "u.json")
            path.write_text(json.dumps({"items": {"A": {"name": "a", "symbol": "BRK-B", "history": history}, "B": {"name": "b", "symbol": "OLD", "history": history}}}), encoding="utf-8")
            self.assertEqual(data.add_members(path, {"BRK.B": days[300]})["dated"], 1)
            lens = Lens(world.load_real(path))
        before, after = View(lens, 299, {}, {}, set()), View(lens, 300, {}, {}, set())
        self.assertIsNone(before.m("A"))
        self.assertIsNotNone(after.m("A"))
        self.assertIsNotNone(before.m("B"))  # no date known: always seen
        changes = '{| class="wikitable" id="changes"\n|-\n! Date\n|-\n|March 3, 2020\n|NEW\n|[[New]]\n|OLD\n|[[Old]]\n|reason\n|-\n|\n|\n|GONE\n|[[Gone]]\n|same day\n|-\n|June 1, 2012\n|OLD\n|[[Old]]\n|\n|\n|joins\n|}'
        self.assertEqual(data.sp500_changes(changes), [("2020-03-03", "NEW", "OLD"), ("2020-03-03", "", "GONE"), ("2012-06-01", "OLD", "")])
        lens.world.securities["B"].member_until = 350
        self.assertIsNotNone(View(lens, 349, {}, {}, set()).m("B"))
        self.assertIsNone(View(lens, 350, {}, {}, set()).m("B"))

    def test_usd_series_is_converted_at_the_latest_rate_and_spliced_without_a_jump(self) -> None:
        usd = [["2020-01-01", 100.0], ["2020-01-02", 110.0], ["2020-01-03", 120.0], ["2020-01-06", 130.0]]
        eur = data.to_eur(usd, [["2020-01-02", 1.1], ["2020-01-05", 1.3]])
        self.assertEqual([day for day, _ in eur], ["2020-01-02", "2020-01-03", "2020-01-06"])  # no rate on the first day
        self.assertAlmostEqual(eur[0][1], 100.0)
        self.assertAlmostEqual(eur[2][1], 100.0)
        joined = data.splice(eur, [["2020-01-03", 50.0], ["2020-01-06", 55.0]])
        self.assertEqual(joined[1:], [["2020-01-03", 50.0], ["2020-01-06", 55.0]])
        self.assertAlmostEqual(joined[0][1], 50.0 * eur[0][1] / eur[1][1])

    def test_fetch_converts_usd_listings_and_their_dividends(self) -> None:
        day0 = 1_577_923_200  # 2020-01-02 00:00 UTC
        stamps = [day0 + 86_400 * i for i in range(700)]

        def chart(currency: str, closes: list[float], dividends: dict | None = None) -> dict:
            result = {"meta": {"currency": currency, "gmtoffset": 0}, "timestamp": stamps, "indicators": {"quote": [{"close": closes}]}, "events": {"dividends": dividends or {}}}
            return {"chart": {"result": [result]}}

        def get_json(url: str, **_: object) -> dict:
            if "EURUSD" in url:
                return chart("USD", [2.0] * 700)
            return chart("USD", [100.0] * 700, {"x": {"date": stamps[10], "amount": 1.0}})

        with tempfile.TemporaryDirectory() as tmp, mock.patch("sc_research.http.get_json", get_json):
            path = Path(tmp) / "us.json"
            result = data.fetch(["US0378331005"], path, known={"US0378331005": {"symbol": "AAPL", "name": "Apple"}})
            item = json.loads(path.read_text(encoding="utf-8"))["items"]["US0378331005"]
        self.assertEqual((result["fetched"], result["failed"]), (1, []))
        self.assertEqual((item["currency"], item["history"][0][1], item["dividends"][0][1]), ("EUR", 50.0, 0.5))

    def test_departed_members_are_added_with_their_dates_and_reused_tickers_are_dropped(self) -> None:
        day0 = 1_577_923_200  # 2020-01-02 00:00 UTC

        def get_json(url: str, **_: object) -> dict:
            if "GONE" in url:
                raise data.http.HttpError("404 no such symbol")
            first = day0 + 86_400 * (900 if "REUSED" in url else 0)  # REUSED starts in mid-2022: another company
            stamps = [first + 86_400 * i for i in range(700)]
            return {"chart": {"result": [{"meta": {"currency": "EUR", "gmtoffset": 0}, "timestamp": stamps, "indicators": {"quote": [{"close": [10.0] * 700}]}, "events": {}}]}}

        changes = [("2023-03-01", "NEW", "REUSED"), ("2021-06-01", "", "LEFT"), ("2021-06-01", "", "GONE"), ("2021-06-01", "", "STAYS"), ("2020-03-02", "LEFT", ""), ("2009-01-01", "", "EARLY")]
        with tempfile.TemporaryDirectory() as tmp, mock.patch("sc_research.http.get_json", get_json):
            path = Path(tmp) / "u.json"
            path.write_text(json.dumps({"items": {"X": {"name": "stays", "symbol": "STAYS", "history": [["2020-01-02", 1.0]]}}}), encoding="utf-8")
            result = data.fetch_departed(path, changes)
            items = json.loads(path.read_text(encoding="utf-8"))["items"]
        self.assertEqual((result["left"], result["with_prices"]), (3, 1))  # EARLY left before 2011, STAYS is a member again
        self.assertEqual(set(items), {"X", "LEFT-LEFT"})
        self.assertEqual((items["LEFT-LEFT"]["member_from"], items["LEFT-LEFT"]["member_until"]), ("2020-03-02", "2021-06-01"))

    def test_benchmarks_are_reported_as_buy_and_hold(self) -> None:
        w = world.synthetic("sideways", 1)
        w.benchmarks["sp500"] = [None] * w.start + [100.0 + i for i in range(len(w.days) - w.start)]
        result = run(Lens(w), Hold(), w.start + 1, w.start + 51, budget=2000)
        self.assertAlmostEqual(result["sp500_pct"], 51.0)  # 100 the day before the start, 151 on the last day
        self.assertEqual(result["sp500_drawdown_pct"], 0)
        self.assertNotIn("msci_world_pct", result)


if __name__ == "__main__":
    unittest.main()
