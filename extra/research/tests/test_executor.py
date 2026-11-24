import datetime as dt
import os
import tempfile
import unittest
from unittest import mock

from sc_executor.executor import KILL, LIVE, LIVE_AUTO, Blocked, Executor
from sc_research import research as research_mod
from sc_research import strategies
from sc_research.journal import Journal
from sc_research.sc import ScError

from .helpers import FakeSc, fixture, research

AAPL = "US0378331005"
CID = "scb1_2c3dc52ff715e1cb3ccf598af7"  # confirmation id in the recorded buy preview
EUR = 407.71  # 457.288 USD at the ECB fixture rate 1.1216


class FakeBroker(FakeSc):
    """FakeSc plus the recorded two-phase trade flow."""

    def __init__(self, confirm_error: ScError | None = None) -> None:
        super().__init__()
        self.confirm_error = confirm_error

    def __call__(self, args):
        if args[:2] != ["broker", "trade"]:
            return super().__call__(args)
        self.calls.append(list(args))
        if "--confirm" in args:
            if self.confirm_error:
                raise self.confirm_error
            return fixture("sc/trade_buy_confirm.json")
        return fixture(f"sc/trade_{args[2]}_preview.json")

    @property
    def confirms(self):
        return [c for c in self.calls if "--confirm" in c]


class ExecutorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (
            mock.patch.dict(os.environ, {"SC_RESEARCH_DATA_DIR": tmp.name}),
            mock.patch.object(research_mod.ecb, "fx_rates", lambda c: research_mod.ecb.parse_fx(fixture("ecb_exr.csv"))),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.strategy(approval_mode="auto")

    def strategy(self, limits=None, **fields):
        # AAPL is already 21% of the fixture depot, so the happy path lifts the weight limit.
        strategies.save({
            "id": "t", "name": "T", "enabled": True, "budget_eur": 2000, "universe": ["holdings"],
            "limits": {"max_order_eur": 500, "max_position_weight_pct": 100, **(limits or {})},
            **fields,
        })

    def executor(self, target="paper:test", broker=None):
        self.broker = broker or FakeBroker()
        ex = Executor(Journal(target=target), research(self.broker))
        self.j = ex.journal
        return ex

    def buy(self, **kw):
        return self.j.add_proposal(**{"strategy_id": "t", "side": "buy", "isin": AAPL, "amount": "500", "rationale": "r", **kw})

    def test_auto_buy_within_limits_is_submitted(self):
        ex = self.executor()
        pid = self.buy()
        out = ex.run_once()[0]
        self.assertEqual((out["status"], out["order_id"], out["notional_eur"], out["approved_by"]), ("executed", "order-1", EUR, "auto"))
        self.assertEqual(self.broker.confirms, [["broker", "trade", "buy", "--isin", AAPL, "--order-type", "market", "--amount", "500", "--confirm", CID]])
        self.assertEqual(self.j.positions("t"), [{"isin": AAPL, "shares": 2.0, "cost": EUR}])
        self.assertEqual(self.j.proposal(pid)["status"], "executed")
        self.assertFalse((self.j.path.parent / "executor.lock").exists())

    def test_limit_breach_waits_for_owner(self):
        for limits, text in (
            ({"max_order_eur": 250}, "max_order_eur"),
            ({"max_day_eur": 400}, "max_day_eur"),
            ({"max_week_eur": 400}, "max_week_eur"),
            ({"max_orders_per_day": 0}, "max_orders_per_day"),
            ({"max_position_weight_pct": 10}, "of the depot"),
        ):
            with self.subTest(text):
                self.strategy(limits, approval_mode="auto")
                ex = self.executor()
                pid = self.buy()
                out = ex.run_once()[0]
                self.assertEqual(out["status"], "pending")
                self.assertIn(text, out["reason"])
                self.assertEqual(self.broker.confirms, [])
                ex.run_once()  # same reason: no second decision row
                self.assertEqual(len(self.j.decisions(pid)), 1)
                self.j.set_status(pid, "rejected", actor="test")

    def test_realised_gains_raise_the_budget_only_when_the_owner_asked_for_it(self):
        for reinvest, blocked in ((False, True), (True, False)):
            with self.subTest(reinvest=reinvest):
                self.strategy(approval_mode="auto", budget_eur=300, reinvest_profits=reinvest)
                ex = self.executor()
                if not self.j.realised("t"):
                    earlier = {"proposal_id": self.buy(isin="US5949181045"), "strategy_id": "t", "isin": "US5949181045", "order_id": "old"}
                    self.j.set_status(earlier["proposal_id"], "rejected", actor="test")
                    old = (dt.datetime.now(dt.UTC) - dt.timedelta(days=30)).isoformat(timespec="seconds")
                    with mock.patch("sc_research.journal.now_iso", lambda: old):  # outside the daily and weekly limits
                        self.j.add_order(**earlier, side="buy", shares=1, price=100, notional=100)
                        self.j.add_order(**earlier, side="sell", shares=1, price=5000, notional=5000)
                pid = self.buy()
                out = ex.run_once()[0]
                self.assertEqual("budget" in (out.get("reason") or ""), blocked, out)
                if blocked:
                    self.j.set_status(pid, "rejected", actor="test")

    def test_budget_universe_and_disabled_strategy(self):
        for fields, text in (({"budget_eur": 300}, "budget"), ({"universe": ["watchlist"]}, "universe"), ({"enabled": False}, "disabled")):
            with self.subTest(text):
                self.strategy(approval_mode="auto", **{"universe": ["holdings", "watchlist"], **fields})
                ex = self.executor()
                isin = "US5949181045" if text == "universe" else AAPL
                pid = self.buy(isin=isin)
                self.assertIn(text, ex.run_once()[0]["reason"])
                self.assertEqual(self.broker.confirms, [])
                self.j.set_status(pid, "rejected", actor="test")

    def test_sell_and_manual_mode_are_never_automatic(self):
        ex = self.executor()
        self.j.add_proposal(strategy_id="t", side="sell", isin=AAPL, shares="1", rationale="r")
        self.assertIn("sells always", ex.run_once()[0]["reason"])
        self.strategy(approval_mode="manual")
        self.buy(isin="DE0007164600")
        self.assertIn("manual mode", ex.run_once()[1]["reason"])
        self.assertEqual([c for c in self.broker.calls if c[:2] == ["broker", "trade"]], [])

    def test_kill_switch_stops_everything(self):
        ex = self.executor()
        pid = self.buy()
        self.j.set_setting(KILL, True)
        self.assertEqual(ex.run_once(), [{"blocked": "kill switch is on"}])
        with self.assertRaises(Blocked):
            ex.approve(pid, CID)
        self.assertEqual(self.broker.calls, [])
        self.assertEqual(self.j.proposal(pid)["status"], "pending")

    def test_real_broker_needs_every_switch(self):
        ex = self.executor(target="live:test")
        pid = self.buy()
        self.assertIn("real broker is switched off", ex.run_once()[0]["reason"])
        self.j.set_setting(LIVE_AUTO, True)
        self.assertIn("real-money trading is not enabled", ex.run_once()[0]["reason"])
        self.j.set_setting(LIVE, True)  # global switch alone is not enough
        self.assertIn("real-money trading is not enabled", ex.run_once()[0]["reason"])
        with self.assertRaises(Blocked):
            ex.approve(pid, CID)
        self.assertIn("blocked", ex.show(pid))
        self.assertEqual([c for c in self.broker.calls if c[:2] == ["broker", "trade"]], [])
        self.strategy(approval_mode="auto", live_enabled=True)
        self.assertEqual(ex.run_once()[0]["status"], "executed")

    def test_manual_show_then_approve(self):
        self.strategy({"max_order_eur": 250})  # owner may override a limit
        ex = self.executor()
        pid = self.buy()
        shown = ex.show(pid)
        self.assertEqual(shown["notional_eur"], EUR)
        self.assertIn("max_order_eur", shown["violations"][0])
        self.assertIn("ex_ante_costs", shown["preview"]["result"])
        self.assertTrue(shown["next_step"].endswith(f"approve {pid} --confirm {CID}"))
        with self.assertRaises(Blocked):
            ex.approve(pid, "scb1_x --acknowledge-appropriateness-warning")
        self.assertEqual(self.j.proposal(pid)["status"], "pending")
        out = ex.approve(pid, CID)
        self.assertEqual((out["status"], out["approved_by"]), ("executed", "owner"))
        self.assertEqual(self.broker.confirms[0][-1], CID)
        with self.assertRaises(Blocked):
            ex.approve(pid, CID)
        self.assertEqual(len(self.broker.confirms), 1)

    def test_reject(self):
        ex = self.executor()
        pid = self.buy()
        ex.reject(pid, "no")
        self.assertEqual(self.j.proposal(pid)["status"], "rejected")
        self.assertEqual(ex.run_once(), [])

    def test_unknown_outcome_blocks_until_resolved(self):
        self.strategy({"max_day_eur": 5000, "max_orders_per_day": 9}, approval_mode="auto")  # both subtests share the journal
        for error in (ScError("sc_timeout", "timed out"), ScError("order_submission_failed", "The submit outcome may be ambiguous")):
            with self.subTest(error.code):
                ex = self.executor(broker=FakeBroker(confirm_error=error))
                pid = self.buy()
                self.assertEqual(ex.run_once()[0]["status"], "unknown")
                other = self.buy(isin="DE0007164600")
                self.assertIn("unknown submission outcome", ex.run_once()[0]["reason"])
                with self.assertRaises(Blocked):
                    ex.approve(other, CID)
                self.assertEqual(len(self.broker.confirms), 1)  # never retried
                self.assertIn("transactions", ex.show(pid))
                with self.assertRaises(Blocked):
                    ex.resolve(pid, "order-999")
                ex.resolve(pid, "order-1")  # fixture: 2 shares for 463.29 USD
                self.assertEqual(self.j.orders()[0]["notional"], 413.06)
                self.j.set_status(other, "rejected", actor="test")

    def test_resolve_not_placed(self):
        ex = self.executor(broker=FakeBroker(confirm_error=ScError("sc_timeout", "timed out")))
        pid = self.buy()
        ex.run_once()
        ex.resolve(pid, None)
        self.assertEqual(self.j.proposal(pid)["status"], "failed")
        self.assertEqual(self.j.orders(), [])

    def test_definite_failures(self):
        for error, status in (
            (ScError("order_submission_failed", "rejected; treat this submit as failed"), "failed"),
            (ScError("confirmation_not_found", "expired"), "pending"),
        ):
            with self.subTest(status):
                ex = self.executor(broker=FakeBroker(confirm_error=error))
                pid = self.buy()
                self.assertEqual(ex.run_once()[0]["status"], status)
                self.assertEqual(self.j.orders(), [])
                self.j.set_status(pid, "rejected", actor="test") if status == "pending" else None

    def test_preview_checks(self):
        preview = fixture("sc/trade_buy_preview.json")
        preview["result"]["suitability"]["requires_appropriateness_warning_acknowledgement"] = True
        failed = fixture("sc/trade_buy_preview.json")
        failed["result"]["pre_trade_checks_passed"] = False
        for data, text in ((preview, "appropriateness"), (failed, "pre-trade")):
            with self.subTest(text):
                ex = self.executor()
                pid = self.buy()
                with mock.patch.object(ex, "sc", lambda args, data=data: data):
                    self.assertIn(text, ex.run_once()[0]["reason"])
                    self.assertIn(text, ex.show(pid)["blocked"])
                self.j.set_status(pid, "rejected", actor="test")

    def test_only_strict_market_orders(self):
        ex = self.executor()
        self.buy(order_type="limit", limit_price="100")
        self.assertIn("market orders only", ex.run_once()[0]["reason"])
        self.buy(isin="DE0007164600", amount="1 --confirm x")
        self.assertIn("invalid --amount", ex.run_once()[1]["reason"])
        self.assertEqual([c for c in self.broker.calls if c[:2] == ["broker", "trade"]], [])

    def test_old_proposals_expire(self):
        ex = self.executor()
        pid = self.buy()
        with self.j._connect() as db:
            db.execute("UPDATE proposals SET created_at = '2026-01-01T00:00:00+00:00'")
        self.assertEqual(ex.run_once()[0]["status"], "expired")
        self.assertEqual(self.j.proposal(pid)["status"], "expired")

    def test_lock(self):
        ex = self.executor()
        self.buy()
        lock = self.j.path.parent / "executor.lock"
        lock.touch()
        with self.assertRaises(Blocked):
            ex.run_once()
        os.utime(lock, (0, 0))  # stale: left by a crash
        self.assertEqual(ex.run_once()[0]["status"], "executed")


if __name__ == "__main__":
    unittest.main()
