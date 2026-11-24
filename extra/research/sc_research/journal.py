"""Persistent research journal: runs, ratings, trade proposals, decisions and orders.

This is the agents' memory and the audit trail. Unlike the cache it is never
pruned. Every row carries a `target` ("paper:<fp>" or "live:<fp>") so paper and
live data never mix. Nothing in here talks to the broker.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from . import sc
from .cache import _default_dir
from .provenance import now_iso

_lock = threading.Lock()

# Proposal lifecycle. `unknown` = submission outcome unclear, needs recovery, never retried blindly.
OPEN_STATUSES = ("pending", "approved", "executing", "unknown")
STATUSES = (*OPEN_STATUSES, "rejected", "executed", "failed", "expired")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, target TEXT NOT NULL, strategy_id TEXT NOT NULL,
    started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL, summary TEXT);
CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY, target TEXT NOT NULL, run_id INTEGER, strategy_id TEXT NOT NULL,
    isin TEXT NOT NULL, name TEXT, score INTEGER NOT NULL, confidence REAL NOT NULL,
    horizon TEXT NOT NULL, thesis TEXT NOT NULL, kill_criteria TEXT NOT NULL, sources TEXT NOT NULL,
    price REAL, currency TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY, target TEXT NOT NULL, run_id INTEGER, strategy_id TEXT NOT NULL,
    rating_id INTEGER, side TEXT NOT NULL, isin TEXT NOT NULL, name TEXT,
    amount TEXT, shares TEXT, order_type TEXT NOT NULL, limit_price TEXT, stop_price TEXT,
    rationale TEXT NOT NULL, status TEXT NOT NULL, status_reason TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY, proposal_id INTEGER NOT NULL, action TEXT NOT NULL,
    actor TEXT NOT NULL, reason TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY, target TEXT NOT NULL, proposal_id INTEGER NOT NULL, strategy_id TEXT NOT NULL,
    side TEXT NOT NULL, isin TEXT NOT NULL, shares REAL, price REAL, notional REAL,
    order_id TEXT, preview TEXT, result TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ratings_isin ON ratings (target, isin, created_at);
CREATE INDEX IF NOT EXISTS proposals_status ON proposals (target, status);
CREATE INDEX IF NOT EXISTS orders_strategy ON orders (target, strategy_id, created_at);
"""


def data_dir() -> Path:
    configured = os.environ.get("SC_RESEARCH_DATA_DIR")
    return Path(configured) if configured else _default_dir()


def current_target() -> str:
    from .research import _env_fingerprint  # research never imports journal

    return f"{'paper' if sc.is_paper() else 'live'}:{_env_fingerprint()}"


class Journal:
    def __init__(self, path: Path | None = None, target: str | None = None) -> None:
        self.path = path or (data_dir() / "journal.sqlite3")
        self.target = target or current_target()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)

    @property
    def paper(self) -> bool:
        return self.target.startswith("paper:")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with _lock, db:
                yield db
        finally:
            db.close()

    def _insert(self, table: str, row: dict[str, Any]) -> int:
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        with self._connect() as db:
            cur = db.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(row.values()))
            return int(cur.lastrowid or 0)

    def _rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._connect() as db:
            return [_decode(dict(r)) for r in db.execute(sql, params).fetchall()]

    # ------------------------------------------------------------- runs

    def start_run(self, strategy_id: str) -> int:
        return self._insert("runs", {"target": self.target, "strategy_id": strategy_id, "started_at": now_iso(), "status": "running"})

    def finish_run(self, run_id: int, status: str, summary: str | None = None) -> None:
        with self._connect() as db:
            db.execute("UPDATE runs SET finished_at = ?, status = ?, summary = ? WHERE id = ? AND target = ?", (now_iso(), status, summary, run_id, self.target))

    def runs(self, strategy_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        where, params = self._where(strategy_id=strategy_id)
        return self._rows(f"SELECT * FROM runs WHERE {where} ORDER BY id DESC LIMIT ?", (*params, limit))

    # ---------------------------------------------------------- ratings

    def add_rating(
        self,
        *,
        strategy_id: str,
        isin: str,
        score: int,
        confidence: float,
        horizon: str,
        thesis: str,
        kill_criteria: list[str],
        sources: list[str],
        name: str | None = None,
        price: float | None = None,
        currency: str | None = None,
        run_id: int | None = None,
    ) -> int:
        if score not in (1, 2, 3, 4, 5):
            raise ValueError("score must be 1 (strong sell) to 5 (strong buy)")
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        if not thesis.strip():
            raise ValueError("thesis must not be empty")
        if not sources:
            raise ValueError("at least one source is required")
        return self._insert(
            "ratings",
            {
                "target": self.target,
                "run_id": run_id,
                "strategy_id": strategy_id,
                "isin": isin,
                "name": name,
                "score": score,
                "confidence": confidence,
                "horizon": horizon,
                "thesis": thesis.strip(),
                "kill_criteria": json.dumps(kill_criteria),
                "sources": json.dumps(sources),
                "price": price,
                "currency": currency,
                "created_at": now_iso(),
            },
        )

    def ratings(self, *, isin: str | None = None, strategy_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        where, params = self._where(isin=isin, strategy_id=strategy_id)
        return self._rows(f"SELECT * FROM ratings WHERE {where} ORDER BY id DESC LIMIT ?", (*params, limit))

    # -------------------------------------------------------- proposals

    def add_proposal(
        self,
        *,
        strategy_id: str,
        side: str,
        isin: str,
        rationale: str,
        amount: str | None = None,
        shares: str | None = None,
        order_type: str = "market",
        limit_price: str | None = None,
        stop_price: str | None = None,
        name: str | None = None,
        rating_id: int | None = None,
        run_id: int | None = None,
    ) -> int:
        if side not in ("buy", "sell"):
            raise ValueError("side must be 'buy' or 'sell'")
        if side == "buy" and (amount is None) == (shares is None):
            raise ValueError("buy needs exactly one of amount or shares")
        if side == "sell" and (shares is None or amount is not None):
            raise ValueError("sell needs shares and no amount")
        if not rationale.strip():
            raise ValueError("rationale must not be empty")
        if self.proposals(isin=isin, strategy_id=strategy_id, statuses=OPEN_STATUSES):
            raise ValueError(f"strategy {strategy_id} already has an open proposal for {isin}")
        now = now_iso()
        return self._insert(
            "proposals",
            {
                "target": self.target,
                "run_id": run_id,
                "strategy_id": strategy_id,
                "rating_id": rating_id,
                "side": side,
                "isin": isin,
                "name": name,
                "amount": amount,
                "shares": shares,
                "order_type": order_type,
                "limit_price": limit_price,
                "stop_price": stop_price,
                "rationale": rationale.strip(),
                "status": "pending",
                "created_at": now,
                "updated_at": now,
            },
        )

    def proposals(
        self,
        *,
        isin: str | None = None,
        strategy_id: str | None = None,
        statuses: tuple[str, ...] | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        where, params = self._where(isin=isin, strategy_id=strategy_id)
        if statuses:
            where += f" AND status IN ({', '.join('?' for _ in statuses)})"
            params += statuses
        return self._rows(f"SELECT * FROM proposals WHERE {where} ORDER BY id DESC LIMIT ?", (*params, limit))

    def proposal(self, proposal_id: int) -> dict[str, Any]:
        rows = self._rows("SELECT * FROM proposals WHERE id = ? AND target = ?", (proposal_id, self.target))
        if not rows:
            raise ValueError(f"no proposal {proposal_id} for target {self.target}")
        return rows[0]

    def set_status(self, proposal_id: int, status: str, *, actor: str, reason: str | None = None, expect: tuple[str, ...] | None = None) -> None:
        """Move a proposal to `status` and record who decided. `expect` guards against races."""
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        now = now_iso()
        with self._connect() as db:
            sql = "UPDATE proposals SET status = ?, status_reason = ?, updated_at = ? WHERE id = ? AND target = ?"
            params: tuple[Any, ...] = (status, reason, now, proposal_id, self.target)
            if expect:
                sql += f" AND status IN ({', '.join('?' for _ in expect)})"
                params += expect
            if db.execute(sql, params).rowcount != 1:
                raise ValueError(f"proposal {proposal_id} is not in state {expect or 'any'}")
            db.execute(
                "INSERT INTO decisions (proposal_id, action, actor, reason, created_at) VALUES (?, ?, ?, ?, ?)",
                (proposal_id, status, actor, reason, now),
            )

    def decisions(self, proposal_id: int) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM decisions WHERE proposal_id = ? ORDER BY id", (proposal_id,))

    # ----------------------------------------------------------- orders

    def add_order(
        self,
        *,
        proposal_id: int,
        strategy_id: str,
        side: str,
        isin: str,
        shares: float | None,
        price: float | None,
        notional: float | None,
        order_id: str | None,
        preview: Any = None,
        result: Any = None,
    ) -> int:
        return self._insert(
            "orders",
            {
                "target": self.target,
                "proposal_id": proposal_id,
                "strategy_id": strategy_id,
                "side": side,
                "isin": isin,
                "shares": shares,
                "price": price,
                "notional": notional,
                "order_id": order_id,
                "preview": json.dumps(preview),
                "result": json.dumps(result),
                "created_at": now_iso(),
            },
        )

    def orders(self, *, strategy_id: str | None = None, isin: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        where, params = self._where(isin=isin, strategy_id=strategy_id)
        return self._rows(f"SELECT * FROM orders WHERE {where} ORDER BY id DESC LIMIT ?", (*params, limit))

    def spent(self, strategy_id: str, since: dt.datetime) -> tuple[float, int]:
        """(buy notional, number of buy orders) of a strategy since `since` (UTC)."""
        with self._connect() as db:
            row = db.execute(
                "SELECT COALESCE(SUM(notional), 0), COUNT(*) FROM orders "
                "WHERE target = ? AND strategy_id = ? AND side = 'buy' AND created_at >= ?",
                (self.target, strategy_id, since.isoformat(timespec="seconds")),
            ).fetchone()
        return float(row[0]), int(row[1])

    def _book(self, strategy_id: str) -> tuple[dict[str, dict[str, float]], float]:
        """(position per ISIN, realised gain) from a strategy's executed orders, on an average-cost basis."""
        held: dict[str, dict[str, float]] = {}
        realised = 0.0
        for o in reversed(self.orders(strategy_id=strategy_id, limit=100_000)):
            p = held.setdefault(o["isin"], {"shares": 0.0, "cost": 0.0})
            shares, notional = float(o["shares"] or 0), float(o["notional"] or 0)
            if o["side"] == "buy":
                p["shares"] += shares
                p["cost"] += notional
            elif p["shares"] > 0 and shares > 0:
                sold = min(shares, p["shares"])
                cost = p["cost"] * sold / p["shares"]
                if notional > 0:  # proceeds unknown (settled by hand without an amount): no gain or loss is counted
                    realised += notional * sold / shares - cost
                p["cost"] -= cost
                p["shares"] -= sold
        return held, realised

    def realised(self, strategy_id: str) -> float:
        """Price gains minus losses of what a strategy has sold, in EUR. Dividends and fees are not in the journal."""
        return round(self._book(strategy_id)[1], 2)

    def positions(self, strategy_id: str) -> list[dict[str, Any]]:
        """What a strategy holds, derived from its executed orders (average-cost basis)."""
        held, _ = self._book(strategy_id)
        return [
            {"isin": isin, "shares": round(p["shares"], 6), "cost": round(p["cost"], 2)}
            for isin, p in held.items()
            if p["shares"] > 1e-9
        ]

    def invested(self, strategy_id: str) -> float:
        return round(sum(p["cost"] for p in self.positions(strategy_id)), 2)

    # --------------------------------------------------------- settings

    def setting(self, key: str, default: Any = None) -> Any:
        with self._connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key: str, value: Any) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value)))

    # ---------------------------------------------------------- helpers

    def _where(self, **filters: str | None) -> tuple[str, tuple[Any, ...]]:
        clauses, params = ["target = ?"], [self.target]
        for column, value in filters.items():
            if value is not None:
                clauses.append(f"{column} = ?")
                params.append(value)
        return " AND ".join(clauses), tuple(params)


JSON_COLUMNS = ("kill_criteria", "sources", "preview", "result")


def _decode(row: dict[str, Any]) -> dict[str, Any]:
    for column in JSON_COLUMNS:
        if isinstance(row.get(column), str):
            row[column] = json.loads(row[column])
    return row
