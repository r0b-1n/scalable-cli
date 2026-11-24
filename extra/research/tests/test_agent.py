import datetime as dt
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sc_research import agent, strategies
from sc_research.journal import Journal


class FakeProc:
    def __init__(self, lines, code=0):
        self.stdin = io.StringIO()
        self.stdin.close = lambda: None  # keep the prompt readable
        self.stdout = iter(lines)
        self.code = code

    def wait(self):
        return self.code

    def kill(self):
        pass


def events(*items):
    return [json.dumps(e) + "\n" for e in items]


SAID = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Screening."}, {"type": "tool_use", "name": "mcp__sc-research__screen_universe", "input": {"strategy_id": "dividend"}}]}}


class AgentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (mock.patch.dict(os.environ, {"SC_RESEARCH_DATA_DIR": tmp.name, "SC_CLAUDE_BIN": "claude-test"}),):
            patch.start()
            self.addCleanup(patch.stop)
        self.journal = Journal(Path(tmp.name) / "journal.sqlite3", target="paper:test")

    def run_with(self, proc):
        self.cmd = None

        def popen(cmd, **kwargs):
            self.cmd, self.cwd = cmd, kwargs.get("cwd")
            return proc

        return agent.run("dividend", journal=self.journal, popen=popen)

    def test_agent_has_web_and_research_tools_only(self):
        proc = FakeProc(events(SAID, {"type": "result", "is_error": False, "result": "Rated two.", "total_cost_usd": 0.5}))
        out = self.run_with(proc)
        opt = lambda name: self.cmd[self.cmd.index(name) + 1]  # noqa: E731
        self.assertEqual(Path(self.cwd), agent.log_path(1).parent)  # its own directory, not the caller's project
        self.assertNotEqual(Path(self.cwd).resolve(), Path.cwd().resolve())
        self.assertEqual(opt("--tools"), "WebSearch,WebFetch")
        self.assertEqual(opt("--allowedTools"), "WebSearch,WebFetch,mcp__sc-research")
        self.assertEqual(opt("--permission-prompts"), "none")
        self.assertEqual(opt("--setting-sources"), "")
        self.assertIn("--strict-mcp-config", self.cmd)
        self.assertFalse({"--dangerously-skip-permissions", "--allow-dangerously-skip-permissions"} & set(self.cmd))
        servers = json.loads(Path(opt("--mcp-config")).read_text(encoding="utf-8"))["mcpServers"]
        self.assertEqual(list(servers), ["sc-research"])
        self.assertEqual(servers["sc-research"]["args"], ["-m", "sc_research", "serve"])
        self.assertIn(f"pass run_id={out['run_id']}", proc.stdin.getvalue())

    def test_finished_run_is_journaled_and_logged(self):
        out = self.run_with(FakeProc(events(SAID, {"type": "result", "is_error": False, "result": "Rated two.", "total_cost_usd": 0.5})))
        self.assertEqual((out["status"], out["summary"], out["cost_usd"]), ("finished", "Rated two.", 0.5))
        row = self.journal.runs("dividend")[0]
        self.assertEqual((row["status"], row["summary"]), ("finished", "Rated two."))
        self.assertIsNotNone(row["finished_at"])
        log = agent.read_log(out["run_id"])["log"]
        self.assertIn("Screening.", log)
        self.assertIn("-> mcp__sc-research__screen_universe", log)

    def test_failures_are_journaled(self):
        for proc in (
            FakeProc(["Not logged in\n"], code=1),
            FakeProc(events({"type": "result", "is_error": True, "result": "boom"})),
            FakeProc(events({"type": "result", "is_error": False, "result": "ok"}), code=1),
            FakeProc(events(SAID)),  # killed by the timeout: no result
        ):
            out = self.run_with(proc)
            self.assertEqual(out["status"], "failed")
            self.assertEqual(self.journal.runs("dividend")[0]["status"], "failed")
        self.assertIn("Not logged in", agent.read_log(self.journal.runs("dividend")[-1]["id"])["log"])

    def test_unknown_strategy_starts_nothing(self):
        with self.assertRaises(ValueError):
            agent.run("nope", journal=self.journal)
        self.assertEqual(self.journal.runs(), [])


class DueTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"SC_RESEARCH_DATA_DIR": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        strategies.save({**strategies.load("dividend"), "enabled": True, "schedule": {"days": ["mon"], "times": ["09:30", "15:00"]}})

    def test_due(self):
        tz = dt.timezone(dt.timedelta(hours=1))
        mon = lambda h, m: dt.datetime(2026, 11, 9, h, m, tzinfo=tz)  # noqa: E731  (a Monday)
        self.assertEqual(strategies.due(mon(9, 29), {}), [])
        self.assertEqual(strategies.due(mon(9, 30), {}), ["dividend"])
        self.assertEqual(strategies.due(mon(12, 0), {"dividend": mon(9, 31)}), [])
        self.assertEqual(strategies.due(mon(15, 0), {"dividend": mon(9, 31)}), ["dividend"])
        # A run started in UTC counts the same.
        self.assertEqual(strategies.due(mon(16, 0), {"dividend": dt.datetime(2026, 11, 9, 14, 5, tzinfo=dt.UTC)}), [])
        self.assertEqual(strategies.due(mon(9, 30) + dt.timedelta(days=1), {}), [])  # Tuesday
        strategies.save({**strategies.load("dividend"), "enabled": False})
        self.assertEqual(strategies.due(mon(9, 30), {}), [])


class OnPathTest(unittest.TestCase):
    def test_a_file_in_the_current_directory_is_never_taken(self):
        from sc_research import sc

        name = "zzagent.exe" if os.name == "nt" else "zzagent"
        with tempfile.TemporaryDirectory() as here, tempfile.TemporaryDirectory() as real:
            for folder in (here, real):
                path = os.path.join(folder, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("#!/bin/sh\n")
                os.chmod(path, 0o755)
            old = os.getcwd()
            os.chdir(here)
            try:
                with mock.patch.dict(os.environ, {"PATH": os.pathsep.join(["", "."])}):
                    self.assertIsNone(sc.on_path("zzagent"))  # only planted in the current directory
                with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([".", real])}):
                    self.assertEqual(os.path.dirname(sc.on_path("zzagent")), real)
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
