import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from sc_research import cli, prices, scenario, strategies


class StrategiesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"SC_RESEARCH_DATA_DIR": tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def test_templates_are_seeded_valid_and_safe(self):
        loaded = strategies.load_all()
        self.assertEqual({s["id"] for s in loaded}, {"quality-value", "momentum-trend", "momentum-defensive", "momentum-hold", "dividend", "news-event"})
        defensive = next(s for s in loaded if s["id"] == "momentum-defensive")
        self.assertIn(prices.REFERENCE[0], defensive["playbook"])  # the paper mock only knows what `prices sync` fetched
        for s in loaded:
            self.assertEqual((s["enabled"], s["approval_mode"], s["live_enabled"]), (False, "manual", False), s["id"])
            self.assertEqual(s["limits"], strategies.DEFAULT_LIMITS)
            self.assertTrue(s["playbook"])

    def test_new_templates_arrive_and_changed_ones_are_adopted_only_on_request(self):
        path = strategies.strategies_dir() / "momentum-defensive.json"
        path.unlink()  # an installation from before this template existed
        self.assertIn("momentum-defensive", {s["id"] for s in strategies.load_all()})
        self.assertEqual(strategies.behind_template(), {})

        mine = strategies.save({**strategies.load("dividend"), "enabled": True, "budget_eur": 750, "playbook": "an older playbook"})
        self.assertEqual(strategies.behind_template(), {"dividend": ["playbook"]})
        self.assertEqual(strategies.load("dividend")["playbook"], "an older playbook")  # reading never overwrites
        adopted = strategies.adopt_template("dividend")
        self.assertEqual((adopted["enabled"], adopted["budget_eur"]), (mine["enabled"], mine["budget_eur"]))
        self.assertNotEqual(adopted["playbook"], "an older playbook")
        self.assertEqual(strategies.behind_template(), {})
        strategies.save({"id": "own-idea", "name": "Mine"})
        with self.assertRaises(ValueError):
            strategies.adopt_template("own-idea")

    def test_scenarios_name_shipped_strategies_and_judge_proposals(self):
        ids = {s["id"] for s in strategies.load_all()}
        for name, spec in scenario.SCENARIOS.items():
            self.assertIn(spec["strategy"], ids, name)
            self.assertTrue(spec["about"] and spec["expect"], name)

        def proposal(side, isin, order_type="market"):
            return {"side": side, "isin": isin, "order_type": order_type}

        held = scenario.HELD
        self.assertEqual(scenario.verdict({"buy": False, "sell": [held]}, [proposal("sell", held)]), [])
        self.assertEqual(scenario.verdict({"buy": True, "sell": []}, [proposal("buy", "DE0007164600")]), [])
        problems = scenario.verdict({"buy": False, "sell": [held]}, [proposal("buy", "DE0007164600", "limit")])
        self.assertEqual(len(problems), 3)  # a buy that should not be, the missing sell, an order type that cannot run
        two = [proposal("buy", "DE0007164600"), proposal("buy", "DE0005552004")]
        self.assertEqual((scenario.verdict({"max_buys": 2}, two), len(scenario.verdict({"max_buys": 1}, two))), ([], 1))
        self.assertEqual(scenario.verdict({"sell": [held]}, [proposal("sell", held), proposal("buy", "DE0007164600")]), [])  # buys not judged here

    def test_validate_rejects_bad_input(self):
        ok = {"id": "x", "name": "X"}
        strategies.validate(ok)
        for bad in (
            {"id": "Bad Id"},
            {"name": ""},
            {"approval_mode": "yolo"},
            {"enabled": "yes"},
            {"reinvest_profits": 1},
            {"budget_eur": -1},
            {"limits": {"max_order_eur": True}},
            {"limits": {"max_position_weight_pct": 101}},
            {"limits": {"surprise": 1}},
            {"universe": []},
            {"schedule": {"days": ["someday"], "times": ["09:30"]}},
            {"schedule": {"days": ["mon"], "times": ["25:00"]}},
            {"typo": 1},
        ):
            with self.assertRaises(ValueError, msg=bad):
                strategies.validate({**ok, **bad})

    def test_save_and_load(self):
        strategies.save({"id": "mine", "name": "Mine", "limits": {"max_order_eur": 100}})
        s = strategies.load("mine")
        self.assertEqual((s["limits"]["max_order_eur"], s["limits"]["max_day_eur"]), (100, 500.0))
        for bad in ("nope", "../x"):
            with self.assertRaises(ValueError):
                strategies.load(bad)

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def test_cli_set_merges_and_validates(self):
        code, out = self.run_cli("strategy", "set", "dividend", '{"enabled": true, "limits": {"max_order_eur": 100}}')
        self.assertEqual(code, 0)
        s = json.loads(out)
        self.assertEqual((s["enabled"], s["limits"]["max_order_eur"], s["limits"]["max_week_eur"]), (True, 100, 1500.0))
        self.assertEqual(self.run_cli("strategy", "set", "dividend", '{"approval_mode": "yolo"}')[0], 1)
        self.assertEqual(self.run_cli("strategy", "set", "dividend", '{"id": "other"}')[0], 1)
        self.assertEqual(strategies.load("dividend")["approval_mode"], "manual")


if __name__ == "__main__":
    unittest.main()
