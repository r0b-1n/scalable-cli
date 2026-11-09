"""Investment strategies as JSON files: universe, criteria, limits, approval mode, schedule.

One file per strategy in `<data dir>/strategies/`, seeded from the templates shipped
in `extra/research/strategies/`. JSON (not TOML) because the CLI and the desktop app
both write these files and the standard library has no TOML writer.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

from .journal import data_dir

TEMPLATES = Path(__file__).resolve().parent.parent / "strategies"
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
TIME_RE = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
APPROVAL_MODES = ("manual", "auto")

# The cautious defaults chosen by the account owner.
DEFAULT_LIMITS = {
    "max_order_eur": 250.0,
    "max_day_eur": 500.0,
    "max_week_eur": 1500.0,
    "max_orders_per_day": 2,
    "max_position_weight_pct": 10.0,
}
DEFAULTS: dict[str, Any] = {
    "enabled": False,
    "approval_mode": "manual",
    "live_enabled": False,
    "budget_eur": 0.0,
    "limits": DEFAULT_LIMITS,
    "universe": ["holdings", "watchlist"],
    "schedule": {"days": ["mon", "tue", "wed", "thu", "fri"], "times": ["09:30"]},
    "criteria": {},
    "playbook": "",
}


def strategies_dir() -> Path:
    path = data_dir() / "strategies"
    if not path.exists():
        path.mkdir(parents=True)
        for template in sorted(TEMPLATES.glob("*.json")):
            shutil.copy(template, path / template.name)
    return path


def validate(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a complete, checked strategy or raise ValueError naming the problem."""
    unknown = set(raw) - set(DEFAULTS) - {"id", "name"}
    if unknown:
        raise ValueError(f"unknown strategy fields: {sorted(unknown)}")
    s = {**DEFAULTS, **raw, "limits": {**DEFAULT_LIMITS, **(raw.get("limits") or {})}}
    if not isinstance(s.get("id"), str) or not ID_RE.fullmatch(s["id"]):
        raise ValueError("id must be lowercase letters, digits and dashes (max 40)")
    if not isinstance(s.get("name"), str) or not s["name"].strip():
        raise ValueError("name must not be empty")
    if s["approval_mode"] not in APPROVAL_MODES:
        raise ValueError(f"approval_mode must be one of {APPROVAL_MODES}")
    for flag in ("enabled", "live_enabled"):
        if not isinstance(s[flag], bool):
            raise ValueError(f"{flag} must be true or false")
    unknown_limits = set(s["limits"]) - set(DEFAULT_LIMITS)
    if unknown_limits:
        raise ValueError(f"unknown limits: {sorted(unknown_limits)}")
    for key, value in {"budget_eur": s["budget_eur"], **s["limits"]}.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"{key} must be a non-negative number")
    if s["limits"]["max_position_weight_pct"] > 100:
        raise ValueError("max_position_weight_pct must be at most 100")
    if not isinstance(s["universe"], list) or not s["universe"] or not all(isinstance(u, str) for u in s["universe"]):
        raise ValueError("universe must be a non-empty list of universe names")
    schedule = s["schedule"]
    if not isinstance(schedule, dict) or set(schedule) != {"days", "times"}:
        raise ValueError("schedule needs exactly 'days' and 'times'")
    if not all(d in DAYS for d in schedule["days"]):
        raise ValueError(f"schedule.days must be from {DAYS}")
    if not all(isinstance(t, str) and TIME_RE.fullmatch(t) for t in schedule["times"]):
        raise ValueError("schedule.times must be HH:MM (local time)")
    if not isinstance(s["criteria"], dict):
        raise ValueError("criteria must be an object")
    if not isinstance(s["playbook"], str):
        raise ValueError("playbook must be text")
    return s


def load(strategy_id: str) -> dict[str, Any]:
    if not ID_RE.fullmatch(strategy_id):
        raise ValueError(f"invalid strategy id {strategy_id!r}")
    path = strategies_dir() / f"{strategy_id}.json"
    if not path.exists():
        raise ValueError(f"unknown strategy {strategy_id!r}")
    return validate(json.loads(path.read_text(encoding="utf-8")))


def load_all() -> list[dict[str, Any]]:
    return [validate(json.loads(p.read_text(encoding="utf-8"))) for p in sorted(strategies_dir().glob("*.json"))]


def save(raw: dict[str, Any]) -> dict[str, Any]:
    s = validate(raw)
    path = strategies_dir() / f"{s['id']}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)  # atomic: a reader never sees a half-written strategy
    return s
