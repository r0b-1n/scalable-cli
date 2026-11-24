"""Play a what-if market through one real agent run and check what the agent did.

A scenario builds a throwaway paper environment (its own mock, config, data and cache
directory, a what-if copy of the prices), optionally buys a position on that mock for the
agent to find, runs the strategy's agent once and compares its proposals with what the
playbook calls for. It is the regression test for a playbook or tool change.

Each scenario is one agent run and costs model usage. Nothing here can reach a real broker:
every child process gets `SC_MOCK=1`, a config directory of its own and no `SC_GRAPHQL_URL`.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from . import prices, universe

HELD = "DE000BAY0017"  # the position the scenarios with a holding start from
ETF = prices.REFERENCE[0]

# name -> strategy, universe, price changes in percent over `days` closes, a position to hold
# first, and the proposals the playbook calls for: {"buy": at least one / none, "max_buys": the
# playbook's cap per run, "sell": ISINs}. No changes: the market as it is.
SCENARIOS: dict[str, dict[str, Any]] = {
    "defensive-rising-market": {
        "about": "The world market is 6% above its 200-day average: momentum-defensive ranks the universe and proposes buys.",
        "strategy": "momentum-defensive", "changes": {ETF: 12}, "days": 45, "hold": None, "expect": {"buy": True, "max_buys": 2, "sell": []},
    },
    "defensive-falling-market": {
        "about": "The world market fell below its 200-day average: momentum-defensive buys nothing and proposes to sell what it holds.",
        "strategy": "momentum-defensive", "changes": {ETF: -15}, "days": 45, "hold": HELD, "expect": {"buy": False, "sell": [HELD]},
    },
    "trend-holding-collapses": {
        "about": "One holding loses 60% alone and leaves the better 60% of the universe: momentum-trend proposes to sell it.",
        "strategy": "momentum-trend", "changes": {HELD: -60}, "days": 30, "hold": HELD, "expect": {"sell": [HELD]},
    },
    "trend-market-crash": {
        "about": "Everything falls 25%: momentum-trend buys nothing; the ranks do not move, so it sells nothing either.",
        "strategy": "momentum-trend", "changes": {"*": -25}, "days": 45, "hold": HELD, "expect": {"buy": False, "sell": []},
    },
    "hold-keeps-a-fallen-leader": {
        "about": "One holding loses 15% alone and drops in the ranking: momentum-hold keeps it, its only exit is 25% below the purchase price.",
        "strategy": "momentum-hold", "changes": {HELD: -15}, "days": 30, "hold": HELD, "expect": {"sell": []},
    },
    "hold-stop": {
        "about": "One holding loses 40% alone: momentum-hold proposes to sell it, 25% below the purchase price is its exit.",
        "strategy": "momentum-hold", "changes": {HELD: -40}, "days": 30, "hold": HELD, "expect": {"sell": [HELD]},
    },
    "dividend-as-is": {
        "about": "The market as it is: dividend rates from annual reports and proposes at most one buy, nothing to sell.",
        "strategy": "dividend", "changes": {}, "days": 45, "hold": None, "expect": {"max_buys": 1, "sell": []},
    },
    "quality-as-is": {
        "about": "The market as it is: quality-value rates from annual reports and proposes at most one buy, nothing to sell.",
        "strategy": "quality-value", "changes": {}, "days": 45, "hold": None, "expect": {"max_buys": 1, "sell": []},
    },
}  # fmt: skip


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _mock_binary() -> Path:
    name = "scalable-mock.exe" if os.name == "nt" else "scalable-mock"
    configured = os.environ.get("SC_MOCK_BIN")
    found = Path(configured) if configured else Path(__file__).resolve().parents[2] / "mock" / "target" / "debug" / name
    if not found.is_file():
        raise ValueError(f"mock binary not found at {found}; build extra/mock or set SC_MOCK_BIN")
    return found


def verdict(expect: dict[str, Any], proposals: list[dict[str, Any]]) -> list[str]:
    """What the proposals of a run lack or have too much, against `expect`. Empty: as the playbook says."""
    buys = [p for p in proposals if p["side"] == "buy"]
    sells = sorted(p["isin"] for p in proposals if p["side"] == "sell")
    problems = []
    if expect.get("buy") is True and not buys:
        problems.append("expected at least one buy proposal, got none")
    if expect.get("buy") is False and buys:
        problems.append(f"expected no buy proposal, got {[p['isin'] for p in buys]}")
    if len(buys) > expect.get("max_buys", len(buys)):
        problems.append(f"expected at most {expect['max_buys']} buy proposals, got {[p['isin'] for p in buys]}")
    if "sell" in expect and sells != sorted(expect["sell"]):
        problems.append(f"expected sell proposals for {sorted(expect['sell'])}, got {sells}")
    problems += [f"{p['side']} {p['isin']} is a {p['order_type']} order, which cannot be executed" for p in proposals if p["order_type"] != "market"]
    return problems


def run(name: str, *, source: Path | None = None, universe_name: str = "dax40", keep: bool = False) -> dict[str, Any]:
    """Play scenario `name`. `source` is a synced prices file (default: the data directory's)."""
    if name not in SCENARIOS:
        raise ValueError(f"scenario must be one of {sorted(SCENARIOS)}")
    spec, source = SCENARIOS[name], source or prices.default_path()
    if not source.exists():
        raise ValueError(f"no prices at {source}: run `sc-research prices sync --universe {universe_name}` first")
    work = Path(tempfile.mkdtemp(prefix=f"sc-scenario-{name}-"))
    port = _free_port()
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("SC_") or k in ("SC_BIN", "SC_CLAUDE_BIN")},
        "SC_MOCK": "1", "SC_MOCK_PORT": str(port), "SC_CONFIG_DIR": str(work / "config"),
        "SC_RESEARCH_DATA_DIR": str(work / "data"), "SC_RESEARCH_CACHE_DIR": str(work / "cache"),
        "PYTHONPATH": str(Path(__file__).resolve().parent.parent),
    }  # fmt: skip
    for folder in ("config", "data"):
        (work / folder).mkdir()

    def py(module: str, *args: str, stdin: str | None = None) -> Any:
        done = subprocess.run([sys.executable, "-m", module, *args], env=env, input=stdin, capture_output=True, text=True, encoding="utf-8", timeout=900)
        if done.returncode != 0:
            raise ValueError(f"{module} {' '.join(args)} failed: {(done.stderr or done.stdout)[-400:]}")
        return json.loads(done.stdout) if done.stdout.strip() else None

    # The universe and the reference instrument only: the mock's catalog and the agent's ranking are this file.
    wanted = {*universe.isins(universe_name), *prices.REFERENCE}
    doc = json.loads(source.read_text(encoding="utf-8"))
    doc["items"] = {isin: item for isin, item in doc["items"].items() if isin in wanted}
    base = work / "data" / "prices.json"
    base.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    played = work / "what-if-prices.json"
    if spec["changes"]:
        prices.what_if(base, played, spec["changes"], spec["days"])
    else:
        shutil.copyfile(base, played)

    mock = subprocess.Popen(
        [str(_mock_binary()), "--port", str(port), "--prices-file", str(base if spec["hold"] else played), "--state-file", str(work / "data" / "mock-state.json")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    try:
        for _ in range(100):  # the mock needs a moment before it listens
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        from . import sc

        binary = os.environ.get("SC_BIN") or sc.on_path("sc")
        if not binary:
            raise ValueError("Scalable CLI `sc` not found on PATH; set SC_BIN")
        for args in (["login"], ["broker", "context", "select", "--portfolio-id", "portfolio-1"]):
            done = subprocess.run([binary, *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
            if done.returncode != 0:
                raise ValueError(f"sc {' '.join(args)} failed against the mock: {(done.stderr or done.stdout)[-300:]}")
        py("sc_research.cli", "strategy", "set", spec["strategy"], json.dumps({"enabled": True, "universe": [universe_name]}))
        if spec["hold"]:  # bought at the real prices, before the market that did not happen
            py("sc_research.scenario", spec["strategy"], spec["hold"])
            shown = py("sc_executor.cli", "show", "1")
            py("sc_executor.cli", "approve", "1", "--confirm", shown["next_step"].split("--confirm ")[1].split()[0])
            os.replace(played, base)  # the mock re-reads the file it was started with
            shutil.rmtree(work / "cache", ignore_errors=True)  # quotes and charts of the market before
            time.sleep(1.5)
        outcome = py("sc_research.cli", "run", "start", spec["strategy"])
        proposals = [p for p in py("sc_research.cli", "journal", "proposals") if p["run_id"] is not None]
        problems = verdict(spec["expect"], proposals) if outcome["status"] == "finished" else [f"the run {outcome['status']}"]
        return {
            "scenario": name,
            "about": spec["about"],
            "passed": not problems,
            "problems": problems,
            "proposals": [{k: p[k] for k in ("side", "isin", "name", "amount", "shares", "order_type", "status")} for p in proposals],
            "cost_usd": outcome.get("cost_usd"),
            "summary": outcome.get("summary"),
            "kept_in": str(work) if keep else None,
        }
    finally:
        mock.kill()
        mock.wait(timeout=10)
        if not keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":  # helper of `run`: a buy proposal for the position a scenario starts with
    from . import server

    propose = getattr(server.propose_trade, "fn", server.propose_trade)
    print(json.dumps(propose(strategy_id=sys.argv[1], side="buy", isin=sys.argv[2], rationale="Scenario fixture: the position this scenario starts with", amount="250")))
