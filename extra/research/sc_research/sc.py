"""Thin runner for the `sc` CLI's machine-readable mode."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any


class ScError(Exception):
    """An `sc` command failed. `code` is the CLI's machine error code when known."""

    def __init__(self, code: str, message: str, hints: list[str] | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.hints = hints or []


def on_path(name: str) -> str | None:
    """The executable `name` in a directory of PATH, never in the current directory.

    `shutil.which` follows Windows and looks in the current directory first. A file planted in
    the directory a command happens to be run from would then be started with the broker session.
    """
    windows = sys.platform == "win32"
    suffixes = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e] if windows and not os.path.splitext(name)[1] else [""]
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not folder or not os.path.isabs(folder):  # "", "." and other relative entries mean the current directory
            continue
        for suffix in suffixes:
            candidate = os.path.join(folder, name + suffix)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    return None


def _binary() -> str:
    configured = os.environ.get("SC_BIN")
    if configured:
        return configured
    found = on_path("sc")
    if not found:
        raise ScError("sc_not_found", "Scalable CLI `sc` not found on PATH; set SC_BIN.")
    return found


def is_paper() -> bool:
    """True only when `sc` is pinned to the local mock (same rule as src/channel.rs).

    An explicit SC_GRAPHQL_URL wins over SC_MOCK in the CLI and can point anywhere,
    so it never counts as paper.
    """
    if os.environ.get("SC_GRAPHQL_URL", "").strip():
        return False
    return os.environ.get("SC_MOCK", "").strip().lower() in ("1", "true", "yes", "on")


def run(args: list[str], *, timeout: float = 120.0) -> Any:
    """Run `sc <args> --json` and return the envelope's `data`.

    Raises ScError with the CLI's own error code, message and hints on failure.
    """
    try:
        proc = subprocess.run(
            [_binary(), *args, "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise ScError("sc_timeout", f"`sc {' '.join(args)}` timed out after {timeout}s") from exc

    stdout = proc.stdout.strip()
    try:
        envelope = json.loads(stdout) if stdout else None
    except json.JSONDecodeError:
        envelope = None

    if isinstance(envelope, dict):
        if envelope.get("ok"):
            return envelope.get("data")
        error = envelope.get("error") or {}
        raise ScError(
            str(error.get("code") or "sc_error"),
            str(error.get("message") or "unknown error"),
            [str(h) for h in envelope.get("hints") or []],
        )
    # No envelope: e.g. an invalid config.toml makes the CLI exit before JSON mode.
    detail = (proc.stderr or stdout or f"exit code {proc.returncode}").strip()
    raise ScError("sc_failed", detail[:2000])
