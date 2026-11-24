"""One headless agent run of a strategy: `claude -p` with the sc-research MCP server.

The agent gets the sc-research tools plus read-only web search and fetch. No shell, no file
tools, no other MCP servers, no user settings. It can write ratings and proposals to the
journal and nothing else; orders are `sc-executor`'s business.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from . import sc, strategies
from .journal import Journal, data_dir

WEB_TOOLS = "WebSearch,WebFetch"
TIMEOUT_S = 45 * 60
LOG_TAIL = 200_000


def log_path(run_id: int) -> Path:
    return data_dir() / "runs" / f"{run_id}.log"


def read_log(run_id: int) -> dict[str, Any]:
    path = log_path(run_id)
    return {"run_id": run_id, "log": path.read_text(encoding="utf-8")[-LOG_TAIL:] if path.exists() else ""}


def _mcp_config() -> Path:
    """The MCP server is this interpreter and this checkout, with the caller's SC_* environment."""
    env = {k: v for k, v in os.environ.items() if k.startswith("SC_")}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
    config = {"mcpServers": {"sc-research": {"command": sys.executable, "args": ["-m", "sc_research", "serve"], "env": env}}}
    path = data_dir() / "runs" / "mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def command(mcp_config: Path) -> list[str]:
    """The prompt goes in on stdin: it is long, multi-line and must not pass through a shell."""
    claude = os.environ.get("SC_CLAUDE_BIN") or sc.on_path("claude")
    if not claude:
        raise ValueError("Claude Code CLI `claude` not found on PATH; set SC_CLAUDE_BIN")
    return [
        claude, "-p", "--output-format", "stream-json", "--verbose",
        "--tools", WEB_TOOLS,  # the only built-in tools that exist in the session
        "--mcp-config", str(mcp_config), "--strict-mcp-config",
        "--allowedTools", f"{WEB_TOOLS},mcp__sc-research",
        "--permission-prompts", "none",  # anything else is denied, nobody is there to ask
        "--setting-sources", "", "--no-session-persistence",
    ]  # fmt: skip


def render(event: dict[str, Any]) -> list[str]:
    """Log lines for one stream-json event: what the agent said and which tools it called."""
    if event.get("type") != "assistant":
        return []
    lines = []
    for block in (event.get("message") or {}).get("content") or []:
        if block.get("type") == "text" and block.get("text", "").strip():
            lines.append(block["text"].strip())
        elif block.get("type") == "tool_use":
            lines.append(f"-> {block.get('name')} {json.dumps(block.get('input'), ensure_ascii=False)[:300]}")
    return lines


def run(strategy_id: str, *, journal: Journal | None = None, popen: Any = subprocess.Popen, timeout: float = TIMEOUT_S) -> dict[str, Any]:
    """Run the strategy's agent once; the run, its status and summary land in the journal."""
    strategy = strategies.load(strategy_id)
    journal = journal or Journal()
    cmd = command(_mcp_config())
    run_id = journal.start_run(strategy_id)
    status, summary, cost = "failed", None, None
    with log_path(run_id).open("w", encoding="utf-8") as log:
        try:
            # In the runs directory, not wherever the caller happens to be: Claude Code reads the
            # instruction files and the git state of its working directory, and neither a project
            # the scheduler was started from nor a file planted there may steer a trading agent.
            proc = popen(cmd, cwd=str(log_path(run_id).parent), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
            timer = threading.Timer(timeout, proc.kill)
            timer.start()
            try:
                proc.stdin.write(strategies.run_prompt(strategy, run_id))
                proc.stdin.close()
                for line in proc.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        event = None
                    if not isinstance(event, dict):
                        log.write(line)  # not stream-json: an error message from the CLI
                    elif event.get("type") == "result":
                        summary, cost = str(event.get("result") or "")[:4000], event.get("total_cost_usd")
                        if not event.get("is_error"):
                            status = "finished"
                    else:
                        log.writelines(f"{text}\n" for text in render(event))
                    log.flush()
                if proc.wait() != 0:
                    status = "failed"
            finally:
                timer.cancel()
        except OSError as exc:
            summary = f"could not start the agent: {exc}"
        if status == "failed":
            summary = summary or "the agent ended without a result (see log; timeout or crash)"
        log.write(f"\n[{status}] {summary}\n")
    journal.finish_run(run_id, status, summary)
    return {"run_id": run_id, "strategy_id": strategy_id, "status": status, "summary": summary, "cost_usd": cost}
