import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pipeline_mcp.core.execution import (
    Process,
    commit_config,
    execute_command,
    extract_run_id,
    list_runs,
    pending_changes,
    read_budget,
    read_run_file,
    run_command,
)

FAKE = str(Path(__file__).resolve().parent / "fake_orchestrator.py")


def _git_repo() -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    for args in (
        ["init", "-q"],
        ["config", "user.email", "test@example.com"],
        ["config", "user.name", "Test"],
        ["config", "core.autocrlf", "false"],
    ):
        subprocess.run(["git", "-C", tmp.name, *args], check=True, capture_output=True)
    return tmp


def _write_state(root: Path, run_id: str, request: str, statuses: list[str]) -> None:
    folder = root / ".pipeline" / run_id
    folder.mkdir(parents=True)
    data = {"request": request, "branch": f"ia/{run_id}", "issues": [{"status": s} for s in statuses]}
    (folder / "state.json").write_text(json.dumps(data), encoding="utf-8")


class CommandsTests(unittest.TestCase):
    def test_run_command_always_plan_only(self):
        command = run_command("o.py", "R", "do something", python="py")
        self.assertEqual(command, ["py", "-u", "o.py", "run", "do something", "--repo", "R", "--plan-only"])
        self.assertNotIn("--yes", command)

    def test_execute_command(self):
        self.assertEqual(execute_command("o.py", "R", "1", python="py"), ["py", "-u", "o.py", "execute", "1", "--repo", "R"])
        self.assertEqual(execute_command("o.py", "R", "1")[0], sys.executable)

    def test_extract_run_id(self):
        self.assertEqual(extract_run_id("Pla guardat a C:\\r\\.pipeline\\20261217-192912\\issues.md"), "20261217-192912")
        self.assertEqual(extract_run_id("Pla guardat a /r/.pipeline/20261217-192912/issues.md"), "20261217-192912")
        self.assertIsNone(extract_run_id("Error: something"))


class RunsTests(unittest.TestCase):
    def test_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(list_runs(tmp), [])
            _write_state(root, "20261201-100000", "old", ["done", "failed", "skipped"])
            _write_state(root, "20261202-100000", "x" * 80, ["pending", "pending"])
            (root / ".pipeline" / "broken").mkdir()
            (root / ".pipeline" / "broken" / "state.json").write_text("{", encoding="utf-8")
            runs = list_runs(tmp)
            self.assertEqual([e.run_id for e in runs], ["20261202-100000", "20261201-100000"])
            self.assertIn("plan not executed", runs[0].summary)
            self.assertIn("…", runs[0].summary)
            self.assertIn("1/3 done, 1 failed", runs[1].summary)

    def test_read_files_and_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(read_run_file(tmp, "x", "report.md"))
            self.assertIsNone(read_budget(tmp))
            (Path(tmp) / "pipeline.json").write_text('{"budget_usd": 2.5}', encoding="utf-8")
            self.assertEqual(read_budget(tmp), 2.5)


class GitTests(unittest.TestCase):
    def test_pending_changes_and_commit_only_config(self):
        tmp = _git_repo()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.assertEqual(pending_changes(tmp.name), [])
        (root / "pipeline.json").write_text("{}", encoding="utf-8")
        (root / "CLAUDE.md").write_text("# Project with accents: ñ", encoding="utf-8")
        (root / "código.py").write_text("x = 1\n", encoding="utf-8")
        (root / ".pipeline" / "1").mkdir(parents=True)
        (root / ".pipeline" / "1" / "state.json").write_text("{}", encoding="utf-8")
        pending = pending_changes(tmp.name)
        self.assertEqual(sorted(pending), ["CLAUDE.md", "código.py", "pipeline.json"])
        ok, message = commit_config(tmp.name, pending)
        self.assertTrue(ok, message)
        self.assertEqual(pending_changes(tmp.name), ["código.py"])
        ok, _ = commit_config(tmp.name, ["código.py"])
        self.assertFalse(ok)

    def test_folder_not_a_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(pending_changes(tmp))


class ProcessTests(unittest.TestCase):
    def test_reads_lines_live(self):
        lines, finished = [], threading.Event()
        codes = []
        Process(
            [sys.executable, "-u", "-c", "print('one'); print('two ✓')"], "",
            on_line=lines.append,
            on_finish=lambda c: (codes.append(c), finished.set()),
        )
        self.assertTrue(finished.wait(10))
        self.assertEqual(lines, ["one", "two ✓"])
        self.assertEqual(codes, [0])

    def test_cancel(self):
        finished = threading.Event()
        process = Process(
            [sys.executable, "-c", "import time; time.sleep(30)"], "",
            on_line=lambda l: None, on_finish=lambda c: finished.set(),
        )
        self.assertTrue(process.active)
        process.cancel()
        self.assertTrue(finished.wait(10))
        self.assertFalse(process.active)

    def test_nonexistent_command(self):
        lines, codes = [], []
        Process(["this-program-does-not-exist-xyz"], "", lines.append, codes.append)
        self.assertEqual(codes, [None])
        self.assertTrue(lines)


if __name__ == "__main__":
    unittest.main()
