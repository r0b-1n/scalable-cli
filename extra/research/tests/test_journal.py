import datetime as dt
import tempfile
import unittest
from pathlib import Path

from sc_research.journal import Journal


class JournalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "journal.sqlite3"
        self.j = Journal(self.path, "paper:test")

    def rating(self, **over):
        args = {"strategy_id": "s1", "isin": "US0378331005", "score": 4, "confidence": 0.7, "horizon": "1y", "thesis": "solid", "kill_criteria": ["dividend cut"], "sources": ["sec:10-K"]}
        return self.j.add_rating(**{**args, **over})

    def buy(self, **over):
        args = {"strategy_id": "s1", "side": "buy", "isin": "US0378331005", "rationale": "rated 4", "amount": "200"}
        return self.j.add_proposal(**{**args, **over})

    def test_rating_round_trip_and_validation(self):
        self.rating()
        row = self.j.ratings(isin="US0378331005")[0]
        self.assertEqual((row["score"], row["kill_criteria"], row["sources"]), (4, ["dividend cut"], ["sec:10-K"]))
        for bad in ({"score": 6}, {"confidence": 1.5}, {"thesis": " "}, {"sources": []}):
            with self.assertRaises(ValueError):
                self.rating(**bad)

    def test_proposal_shapes(self):
        for bad in ({"shares": "1"}, {"amount": None}, {"side": "hold"}, {"rationale": ""}, {"side": "sell"}, {"side": "sell", "amount": None}):
            with self.assertRaises(ValueError, msg=bad):
                self.buy(**bad)
        self.buy(side="sell", amount=None, shares="2", isin="DE0007164600")

    def test_one_open_proposal_per_strategy_and_isin(self):
        first = self.buy()
        with self.assertRaises(ValueError):
            self.buy()
        self.buy(strategy_id="s2")
        self.j.set_status(first, "rejected", actor="user", reason="no")
        self.buy()

    def test_set_status_records_decision_and_guards_state(self):
        pid = self.buy()
        self.j.set_status(pid, "approved", actor="user", expect=("pending",))
        with self.assertRaises(ValueError):
            self.j.set_status(pid, "approved", actor="user", expect=("pending",))
        with self.assertRaises(ValueError):
            self.j.set_status(pid, "done", actor="user")
        self.assertEqual(self.j.proposal(pid)["status"], "approved")
        self.assertEqual([(d["action"], d["actor"]) for d in self.j.decisions(pid)], [("approved", "user")])

    def test_spent_and_positions(self):
        pid = self.buy()
        order = {"proposal_id": pid, "strategy_id": "s1", "isin": "US0378331005", "order_id": "o"}
        self.j.add_order(**order, side="buy", shares=2, price=100, notional=200)
        self.j.add_order(**order, side="buy", shares=2, price=150, notional=300)
        self.j.add_order(**order, side="sell", shares=1, price=200, notional=200)
        since = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
        self.assertEqual(self.j.spent("s1", since), (500.0, 2))
        self.assertEqual(self.j.spent("s1", dt.datetime.now(dt.UTC) + dt.timedelta(days=1)), (0.0, 0))
        self.assertEqual(self.j.positions("s1"), [{"isin": "US0378331005", "shares": 3.0, "cost": 375.0}])
        self.assertEqual(self.j.invested("s1"), 375.0)
        self.assertEqual(self.j.realised("s1"), 75.0)  # one share sold at 200, average cost 125
        self.j.add_order(**order, side="sell", shares=3, price=100, notional=300)
        self.assertEqual((self.j.realised("s1"), self.j.invested("s1")), (0.0, 0.0))  # the loss of 75 cancels the gain

    def test_sells_with_missing_figures_do_not_break_the_book(self):
        order = {"proposal_id": self.buy(), "strategy_id": "s1", "isin": "US0378331005", "order_id": "o"}
        self.j.add_order(**order, side="buy", shares=4, price=100, notional=400)
        self.j.add_order(**order, side="sell", shares=0, price=None, notional=0)  # settled by hand, quantity unknown
        self.assertEqual((self.j.invested("s1"), self.j.realised("s1")), (400.0, 0.0))
        self.j.add_order(**order, side="sell", shares=1, price=None, notional=0)  # quantity known, proceeds unknown
        self.assertEqual((self.j.invested("s1"), self.j.realised("s1")), (300.0, 0.0))  # not booked as a loss of 100
        self.assertEqual(self.j.positions("s2"), [])

    def test_paper_and_live_never_mix(self):
        pid = self.buy()
        self.rating()
        live = Journal(self.path, "live:test")
        self.assertFalse(live.paper)
        self.assertEqual((live.proposals(), live.ratings()), ([], []))
        with self.assertRaises(ValueError):
            live.proposal(pid)
        with self.assertRaises(ValueError):
            live.set_status(pid, "approved", actor="user")

    def test_runs_and_settings(self):
        run = self.j.start_run("s1")
        self.j.finish_run(run, "ok", "2 ratings")
        self.assertEqual((self.j.runs("s1")[0]["status"], self.j.runs("s1")[0]["summary"]), ("ok", "2 ratings"))
        self.assertIs(self.j.setting("kill_switch", False), False)
        self.j.set_setting("kill_switch", True)
        self.assertIs(Journal(self.path, "live:test").setting("kill_switch"), True)


if __name__ == "__main__":
    unittest.main()
