"""Launch the orchestrator's `run --plan-only` and `execute <id>` and read their results.

Without tkinter. The process output is delivered line by line through callbacks
called from a background thread, which the UI must hand over to its own thread.
"""

import json
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

CONFIG_FILES = ("pipeline.json", "CLAUDE.md", ".gitignore")

_ID_RE = re.compile(r"\.pipeline[\\/](\d{8}-\d{6})[\\/]")


def run_command(orchestrator_path: str, root: str, request: str, python: str | None = None) -> list[str]:
    """Always with --plan-only: the plan is approved in the interface, not in the terminal."""
    return [python or sys.executable, "-u", orchestrator_path, "run", request, "--repo", root, "--plan-only"]


def execute_command(orchestrator_path: str, root: str, run_id: str, python: str | None = None) -> list[str]:
    return [python or sys.executable, "-u", orchestrator_path, "execute", run_id, "--repo", root]


def extract_run_id(text: str) -> str | None:
    """Extracts the id from the line «Pla guardat a …/.pipeline/<id>/issues.md»."""
    match = _ID_RE.search(text)
    return match.group(1) if match else None


@dataclass(frozen=True)
class Run:
    run_id: str
    request: str
    branch: str
    total: int
    done: int
    failed: int
    pending: int

    @property
    def summary(self) -> str:
        if self.pending == self.total:
            state = "plan not executed"
        else:
            state = f"{self.done}/{self.total} done"
            if self.failed:
                state += f", {self.failed} failed"
        request = self.request if len(self.request) <= 60 else self.request[:57] + "…"
        return f"{self.run_id} · {state} · {request}"


def list_runs(root: str) -> list[Run]:
    """Executions in .pipeline/, from newest to oldest."""
    folder = Path(root) / ".pipeline"
    if not folder.is_dir():
        return []
    result = []
    for state_file in sorted(folder.glob("*/state.json"), reverse=True):
        try:
            data = json.loads(state_file.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        issues = data.get("issues") or []
        statuses = [i.get("status") for i in issues if isinstance(i, dict)]
        result.append(
            Run(
                run_id=state_file.parent.name,
                request=str(data.get("request", "")),
                branch=str(data.get("branch", "")),
                total=len(statuses),
                done=statuses.count("done"),
                failed=statuses.count("failed"),
                pending=statuses.count("pending"),
            )
        )
    return result


def read_run_file(root: str, run_id: str, name: str) -> str | None:
    """Reads issues.md or report.md from an execution. None if it does not exist."""
    path = Path(root) / ".pipeline" / run_id / name
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def read_budget(root: str) -> float | None:
    """budget_usd from the repository's pipeline.json, or None if it cannot be read."""
    try:
        data = json.loads((Path(root) / "pipeline.json").read_text(encoding="utf-8"))
        return float(data["budget_usd"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _git(root: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", "-C", root, *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30,
    )


def pending_changes(root: str) -> list[str] | None:
    """Paths with uncommitted changes (without .pipeline/). None if git fails."""
    try:
        result = _git(root, "status", "--porcelain", "--untracked-files=all")
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    paths = []
    for line in result.stdout.splitlines():
        path = line[3:].strip().strip('"')
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if path and not path.startswith(".pipeline/"):
            paths.append(path)
    return paths


def commit_config(root: str, paths: list[str]) -> tuple[bool, str]:
    """Commits only the configuration files that are among `paths`."""
    files = [r for r in paths if r in CONFIG_FILES]
    if not files:
        return False, "No pending configuration files."
    try:
        add = _git(root, "add", "--", *files)
        if add.returncode != 0:
            return False, add.stderr.strip() or "git add failed."
        commit = _git(root, "commit", "-m", "Configure the planner + executor pipeline", "--", *files)
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return False, "Could not run git."
    if commit.returncode != 0:
        return False, (commit.stderr or commit.stdout).strip() or "git commit failed."
    return True, "Commit done: " + ", ".join(files)


class Process:
    """Orchestrator process with output read line by line in a thread."""

    def __init__(
        self,
        command: list[str],
        cwd: str,
        on_line: Callable[[str], None],
        on_finish: Callable[[int | None], None],
    ) -> None:
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        options = {}
        if sys.platform.startswith("win"):
            options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._on_line = on_line
        self._on_finish = on_finish
        try:
            self.popen = subprocess.Popen(
                command, cwd=cwd or None, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                env=env, **options,
            )
        except (FileNotFoundError, OSError) as e:
            self.popen = None
            on_line(f"Could not launch the process: {e}")
            on_finish(None)
            return
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        assert self.popen and self.popen.stdout
        with self.popen.stdout:
            for line in self.popen.stdout:
                self._on_line(line.rstrip("\n"))
        self._on_finish(self.popen.wait())

    @property
    def active(self) -> bool:
        return self.popen is not None and self.popen.poll() is None

    def cancel(self) -> None:
        if self.active:
            self.popen.terminate()
