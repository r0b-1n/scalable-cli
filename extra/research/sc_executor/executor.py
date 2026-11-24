"""Checks trade proposals from the journal and runs the CLI's two-phase trade flow for them.

Who may release an order:
- the account owner, with `approve <id> --confirm <confirmation id>`: the id comes from `show`,
  so phase 2 submits exactly the previewed order with exactly the disclosed costs;
- the executor itself (`run_once`), only for buys of strategies in `auto` mode that pass every
  limit. Everything else waits for the owner, with the reason recorded on the proposal.

Hard stops for both: kill switch, real-money trading not enabled (global switch and
strategy.live_enabled), an order whose outcome is still unknown, failed pre-trade checks.
Against the real broker `auto` additionally needs its own switch, which is off by default: the
CLI's phase-1 rule (`forbid_automatic_phase_2_execution`) asks for a human between the phases.
"""

from __future__ import annotations

import datetime as dt
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from sc_research import strategies
from sc_research.journal import Journal
from sc_research.providers import ecb
from sc_research.research import DECIMAL_RE, ISIN_RE, Research
from sc_research.sc import ScError

KILL, LIVE, LIVE_AUTO = "kill_switch", "live_enabled", "live_auto_enabled"
SWITCHES = (KILL, LIVE, LIVE_AUTO)
MAX_AGE = dt.timedelta(hours=72)  # older pending proposals expire: the research behind them is stale
LOCK_STALE_S = 1200
UNRESOLVED = ("executing", "unknown")


class Blocked(ValueError):
    """The executor refuses to act; the message says why."""


class Executor:
    def __init__(self, journal: Journal | None = None, research: Research | None = None) -> None:
        self.journal = journal or Journal()
        self.research = research or Research()
        self.sc: Callable[[list[str]], Any] = self.research._sc_run

    # ------------------------------------------------------------ owner

    def status(self) -> dict[str, Any]:
        j = self.journal
        counts: dict[str, int] = {}
        for p in j.proposals(limit=100_000):
            counts[p["status"]] = counts.get(p["status"], 0) + 1
        return {"target": j.target, "paper": j.paper, **{key: bool(j.setting(key, False)) for key in SWITCHES}, "proposals": counts}

    def show(self, proposal_id: int) -> dict[str, Any]:
        """The proposal with a fresh phase-1 preview (full cost disclosure) and its limit check."""
        p = self.journal.proposal(proposal_id)
        out: dict[str, Any] = {"proposal": p, "decisions": self.journal.decisions(proposal_id)}
        if p["status"] in UNRESOLVED:
            out["transactions"] = self.sc(["broker", "transactions", "--isin", p["isin"]])
            out["next_step"] = f"find the order above, then: sc-executor resolve {proposal_id} --order-id <id> | --not-placed"
        elif p["status"] == "pending":
            try:
                strategy = strategies.load(p["strategy_id"])
                self._gate(strategy)
                preview = self.sc(_args(p))
                self._pre_trade(preview)
                violations, notional = self._violations(p, strategy, preview)
                out |= {
                    "preview": preview,
                    "notional_eur": notional,
                    "violations": violations,
                    "next_step": f"sc-executor approve {proposal_id} --confirm {preview['confirmation']['id']}",
                }
            except Blocked as exc:
                out["blocked"] = str(exc)
        return out

    def approve(self, proposal_id: int, confirmation_id: str) -> dict[str, Any]:
        """Owner approval: submit phase 2 for the confirmation id that `show` returned."""
        with self._lock():
            p = self.journal.proposal(proposal_id)
            if p["status"] != "pending":
                raise Blocked(f"proposal {proposal_id} is {p['status']}, not pending")
            self._gate(strategies.load(p["strategy_id"]))
            return self._submit(p, _args(p), confirmation_id, "owner")

    def reject(self, proposal_id: int, reason: str | None = None) -> dict[str, Any]:
        self.journal.set_status(proposal_id, "rejected", actor="owner", reason=reason, expect=("pending",))
        return {"proposal_id": proposal_id, "status": "rejected"}

    def resolve(self, proposal_id: int, order_id: str | None) -> dict[str, Any]:
        """Settle a submission with an unknown outcome after the owner checked the transactions."""
        with self._lock():
            p = self.journal.proposal(proposal_id)
            if p["status"] not in UNRESOLVED:
                raise Blocked(f"proposal {proposal_id} is {p['status']}; only {UNRESOLVED} need resolving")
            if order_id is None:
                self.journal.set_status(proposal_id, "failed", actor="owner", reason="owner confirmed that no order was created")
                return {"proposal_id": proposal_id, "status": "failed"}
            data = self.sc(["broker", "transactions", "--isin", p["isin"]])
            tx = next((t for t in (data.get("result") or {}).get("items") or [] if t.get("id") == order_id), None)
            if tx is None or str(tx.get("side", "")).lower() != p["side"]:
                raise Blocked(f"no {p['side']} transaction {order_id!r} for {p['isin']} at the broker")
            shares = float(tx.get("quantity") or 0)
            amount = round(self._to_eur(abs(float(tx.get("amount") or 0)), tx.get("currency") or "EUR"), 2)
            self.journal.add_order(
                proposal_id=proposal_id,
                strategy_id=p["strategy_id"],
                side=p["side"],
                isin=p["isin"],
                shares=shares,
                price=amount / shares if shares else None,
                notional=amount,
                order_id=order_id,
                result=tx,
            )
            self.journal.set_status(proposal_id, "executed", actor="owner", reason=f"resolved with order {order_id}")
            return {"proposal_id": proposal_id, "status": "executed", "order_id": order_id}

    # ------------------------------------------------------------- auto

    def run_once(self) -> list[dict[str, Any]]:
        """Go through the pending proposals, oldest first; submit what `auto` allows."""
        with self._lock():
            if self.journal.setting(KILL, False):
                return [{"blocked": "kill switch is on"}]
            return [self._auto(p) for p in reversed(self.journal.proposals(statuses=("pending",), limit=100_000))]

    def _auto(self, p: dict[str, Any]) -> dict[str, Any]:
        if dt.datetime.now(dt.UTC) - dt.datetime.fromisoformat(p["created_at"]) > MAX_AGE:
            self.journal.set_status(p["id"], "expired", actor="executor", reason=f"older than {MAX_AGE}", expect=("pending",))
            return {"proposal_id": p["id"], "status": "expired"}
        try:
            strategy = strategies.load(p["strategy_id"])
            if strategy["approval_mode"] != "auto":
                return self._wait(p, "strategy is in manual mode")
            if p["side"] != "buy":
                return self._wait(p, "sells always need the owner's approval")
            if not self.journal.paper and not self.journal.setting(LIVE_AUTO, False):
                return self._wait(p, "automatic execution against the real broker is switched off")
            self._gate(strategy)
            args = _args(p)
            preview = self.sc(args)
            self._pre_trade(preview)
            violations, _ = self._violations(p, strategy, preview)
            if violations:
                return self._wait(p, "; ".join(violations))
            return self._submit(p, args, preview["confirmation"]["id"], "auto")
        except (ValueError, ScError) as exc:  # Blocked is a ValueError
            return self._wait(p, str(exc)[:500])

    def _wait(self, p: dict[str, Any], reason: str) -> dict[str, Any]:
        if p.get("status_reason") != reason:  # one decision row per change, not per run
            self.journal.set_status(p["id"], "pending", actor="executor", reason=reason, expect=("pending",))
        return {"proposal_id": p["id"], "status": "pending", "reason": reason}

    # ----------------------------------------------------------- checks

    def _gate(self, strategy: dict[str, Any]) -> None:
        j = self.journal
        if j.setting(KILL, False):
            raise Blocked("kill switch is on")
        if not j.paper and not (j.setting(LIVE, False) and strategy["live_enabled"]):
            raise Blocked("real-money trading is not enabled (needs the global switch and strategy.live_enabled)")
        stuck = [p["id"] for p in j.proposals(statuses=UNRESOLVED)]
        if stuck:
            raise Blocked(f"proposals {stuck} have an unknown submission outcome; resolve them first")

    @staticmethod
    def _pre_trade(preview: dict[str, Any]) -> None:
        result = preview["result"]
        if not result.get("pre_trade_checks_passed"):
            raise Blocked("the broker's pre-trade checks did not pass")
        if (result.get("suitability") or {}).get("requires_appropriateness_warning_acknowledgement"):
            raise Blocked("the broker shows an appropriateness warning; such an order must be placed by the owner directly")

    def _to_eur(self, amount: float, currency: str) -> float:
        if currency == "EUR":
            return amount
        rates, _ = self.research._fx([currency])
        eur = ecb.convert(amount, currency, "EUR", rates)
        if eur is None:
            raise Blocked(f"no ECB reference rate for {currency}; cannot check EUR limits")
        return eur

    def _violations(self, p: dict[str, Any], strategy: dict[str, Any], preview: dict[str, Any]) -> tuple[list[str], float]:
        """Limit breaches (they send the proposal to the owner) and the order's EUR volume."""
        j, sid, isin, result = self.journal, p["strategy_id"], p["isin"], preview["result"]
        notional = round(self._to_eur(float(result["calculation"]["estimated_order_volume"]), result["market_quote"]["currency"]), 2)
        out = [] if strategy["enabled"] else ["strategy is disabled"]
        if p["side"] == "sell":
            held = next((x["shares"] for x in j.positions(sid) if x["isin"] == isin), 0.0)
            if float(result["calculation"]["shares"]) > held + 1e-9:
                out.append(f"sells {result['calculation']['shares']} shares but the strategy holds {held}")
            return out, notional
        limits, now = strategy["limits"], dt.datetime.now(dt.UTC)
        budget = round(strategy["budget_eur"] + (j.realised(sid) if strategy["reinvest_profits"] else 0.0), 2)
        day, orders_today = j.spent(sid, now - dt.timedelta(days=1))
        week, _ = j.spent(sid, now - dt.timedelta(days=7))
        holdings = (self.sc(["broker", "holdings"]).get("result") or {}).get("items") or []
        total = sum(float(h.get("valuation") or 0) for h in holdings) + notional
        position = sum(float(h.get("valuation") or 0) for h in holdings if h.get("isin") == isin) + notional
        checks = (
            (isin in self.research.universes(strategy["universe"]), "security is not in the strategy's universe"),
            (notional <= limits["max_order_eur"], f"order {notional} EUR exceeds max_order_eur {limits['max_order_eur']}"),
            (j.invested(sid) + notional <= budget, f"exceeds the budget of {budget} EUR ({j.invested(sid)} invested)"),
            (day + notional <= limits["max_day_eur"], f"exceeds max_day_eur {limits['max_day_eur']} ({round(day, 2)} spent in 24h)"),
            (week + notional <= limits["max_week_eur"], f"exceeds max_week_eur {limits['max_week_eur']} ({round(week, 2)} spent in 7 days)"),
            (orders_today < limits["max_orders_per_day"], f"already {orders_today} orders in 24h (max_orders_per_day {limits['max_orders_per_day']})"),
            (position / total * 100 <= limits["max_position_weight_pct"], f"position would be {position / total * 100:.1f}% of the depot (max {limits['max_position_weight_pct']}%)"),
        )
        return out + [message for ok, message in checks if not ok], notional

    # ---------------------------------------------------------- phase 2

    def _submit(self, p: dict[str, Any], args: list[str], confirmation_id: str, actor: str) -> dict[str, Any]:
        j, pid = self.journal, p["id"]
        if not confirmation_id.startswith("scb1_") or not confirmation_id[5:].isalnum():
            raise Blocked(f"invalid confirmation id {confirmation_id!r}")
        j.set_status(pid, "executing", actor=actor, expect=("pending",))
        try:
            data = self.sc([*args, "--confirm", confirmation_id])
            result = data["result"]
            if not result["order_submission"].get("submitted"):
                raise ScError("not_submitted", str(result["order_submission"]))
        except ScError as exc:
            if exc.code == "sc_timeout" or (exc.code == "order_submission_failed" and "treat this submit as failed" not in exc.message):
                status = "unknown"  # an order may exist: never retried, the owner resolves it
            elif exc.code.startswith("confirmation_"):
                status = "pending"  # nothing was sent; a new preview is needed
            else:
                status = "failed"
            j.set_status(pid, status, actor="executor", reason=str(exc)[:500], expect=("executing",))
            return {"proposal_id": pid, "status": status, "reason": str(exc)[:500]}
        # The order exists from here on: nothing below may lose it.
        calc, currency = result["calculation"], result["market_quote"]["currency"]
        volume, note = float(calc["estimated_order_volume"]), None
        try:
            volume = round(self._to_eur(volume, currency), 2)
        except Exception as exc:  # noqa: BLE001
            note = f"notional recorded in {currency}, not EUR: {exc}"[:300]
        order_id = result["order_submission"].get("order_id")
        j.add_order(
            proposal_id=pid,
            strategy_id=p["strategy_id"],
            side=p["side"],
            isin=p["isin"],
            shares=float(calc["shares"]),
            price=volume / float(calc["shares"]),
            notional=volume,
            order_id=order_id,
            result=result,
        )
        j.set_status(pid, "executed", actor="executor", reason=note, expect=("executing",))
        return {"proposal_id": pid, "status": "executed", "order_id": order_id, "notional_eur": volume, "approved_by": actor}

    @contextmanager
    def _lock(self) -> Iterator[None]:
        """One executor at a time: the CLI keeps a single pending trade confirmation per config dir."""
        path = self.journal.path.parent / "executor.lock"
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            if time.time() - path.stat().st_mtime < LOCK_STALE_S:
                raise Blocked("another sc-executor is running") from None
            os.utime(path)  # left behind by a crash
        try:
            yield
        finally:
            path.unlink(missing_ok=True)


def _args(p: dict[str, Any]) -> list[str]:
    """Phase-1 argv of a proposal. Strict shapes: journal content must not smuggle flags into argv."""
    if p["order_type"] != "market":
        raise Blocked("the executor handles market orders only so far")
    if p["side"] not in ("buy", "sell") or not ISIN_RE.fullmatch(p["isin"]):
        raise Blocked("proposal has an invalid side or ISIN")
    args = ["broker", "trade", p["side"], "--isin", p["isin"], "--order-type", "market"]
    for flag, value in (("--amount", p["amount"]), ("--shares", p["shares"])):
        if value is not None:
            if not DECIMAL_RE.fullmatch(str(value)):
                raise Blocked(f"proposal has an invalid {flag} value")
            args += [flag, str(value)]
    return args
