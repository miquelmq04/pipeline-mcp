import os
import re
import subprocess
import sys
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pipeline_mcp.core import execution
from pipeline_mcp.core.diagnostics import run_doctor
from pipeline_mcp.mcp.common import (
    ORCHESTRATOR_PROPERTY,
    REPO_PROPERTY,
    repo_path,
    resolve_orchestrator,
    schema,
)
from pipeline_mcp.mcp.protocol import ToolError, Tool

_RE_RUN_ID = re.compile(r"^[0-9A-Za-z_-]+$")


def _run_id(arguments: dict) -> str:
    value = arguments.get("run_id")
    if not isinstance(value, str) or not _RE_RUN_ID.fullmatch(value):
        raise ToolError("Invalid run_id.")
    return value


@dataclass
class LaunchedProcess:
    id: str
    kind: str
    popen: subprocess.Popen
    log: Path
    run_id: str | None


_PROCESSES: dict[str, LaunchedProcess] = {}
_LOCK = threading.Lock()


def launch(
    command: list[str],
    repo: str,
    kind: str,
    run_id: str | None = None,
) -> LaunchedProcess:
    id_ = f"{kind}-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    folder = Path(repo) / ".pipeline" / "_processes"
    log = folder / f"{id_}.log"
    options = (
        {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
        if sys.platform.startswith("win")
        else {}
    )

    try:
        folder.mkdir(parents=True, exist_ok=True)
        with open(log, "w", encoding="utf-8") as output:
            popen = subprocess.Popen(
                command,
                cwd=repo,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                env=dict(
                    os.environ,
                    PYTHONUTF8="1",
                    PYTHONIOENCODING="utf-8",
                ),
                **options,
            )
    except OSError as e:
        raise ToolError(f"Could not start the process: {e}") from e

    process = LaunchedProcess(
        id=id_,
        kind=kind,
        popen=popen,
        log=log,
        run_id=run_id,
    )
    with _LOCK:
        _PROCESSES[id_] = process
    return process


def tool_plan(arguments: dict) -> dict:
    repo = repo_path(arguments)
    request = str(arguments.get("request", "")).strip()
    if not request:
        raise ToolError("The request is empty.")
    orchestrator = resolve_orchestrator(arguments)
    process = launch(
        execution.run_command(orchestrator, repo, request),
        repo,
        "plan",
    )
    return {
        "process": process.id,
        "log": str(process.log),
        "message": (
            "Planning started in the background. "
            "Call process_status until it finishes."
        ),
    }


def tool_execute(arguments: dict) -> dict:
    repo = repo_path(arguments)
    run_id = _run_id(arguments)
    if not (Path(repo) / ".pipeline" / run_id / "state.json").exists():
        raise ToolError(
            f"Run {run_id} does not exist in this repository."
        )
    orchestrator = resolve_orchestrator(arguments)
    process = launch(
        execution.execute_command(orchestrator, repo, run_id),
        repo,
        "execute",
        run_id,
    )
    return {
        "process": process.id,
        "log": str(process.log),
        "message": (
            "Execution started in the background. "
            "Call process_status until it finishes."
        ),
    }


def tool_process_status(arguments: dict) -> dict:
    id_ = str(arguments["process"])
    with _LOCK:
        process = _PROCESSES.get(id_)
    if process is None:
        raise ToolError(
            f"There is no process with id {id_}. Processes are lost if "
            "the server restarts; call list_runs."
        )

    n = arguments.get("lines", 40)
    if not isinstance(n, int) or isinstance(n, bool):
        n = 40
    n = max(1, min(500, n))

    code = process.popen.poll()
    try:
        text = process.log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""

    run_id = execution.extract_run_id(text) or process.run_id
    return {
        "process": process.id,
        "kind": process.kind,
        "finished": code is not None,
        "exit_code": code,
        "run_id": run_id,
        "last_lines": text.splitlines()[-n:],
    }


def tool_diagnose(arguments: dict) -> dict:
    repo = repo_path(arguments)
    orchestrator = resolve_orchestrator(arguments)
    exit_code, output = run_doctor(orchestrator, repo)
    if exit_code is None:
        raise ToolError(output)
    return {
        "exit_code": exit_code,
        "ok": exit_code == 0,
        "output": output,
    }


def tool_list_runs(arguments: dict) -> dict:
    repo = repo_path(arguments)
    return {
        "runs": [
            {
                "run_id": e.run_id,
                "request": e.request,
                "branch": e.branch,
                "total": e.total,
                "done": e.done,
                "failed": e.failed,
                "pending": e.pending,
                "summary": e.summary,
            }
            for e in execution.list_runs(repo)
        ]
    }


def tool_read_plan(arguments: dict) -> dict:
    repo = repo_path(arguments)
    run_id = _run_id(arguments)
    text = execution.read_run_file(repo, run_id, "issues.md")
    if text is None:
        raise ToolError(
            f"Run {run_id} has no plan (issues.md)."
        )
    return {"run_id": run_id, "plan": text}


def tool_read_report(arguments: dict) -> dict:
    repo = repo_path(arguments)
    run_id = _run_id(arguments)
    text = execution.read_run_file(repo, run_id, "report.md")
    if text is None:
        raise ToolError(
            f"Run {run_id} has no report yet (report.md): "
            "it may not have been executed or may not have finished."
        )
    return {"run_id": run_id, "report": text}


_REQUEST_PROPERTY = {
    "type": "string",
    "description": "Request or task to plan.",
}
_RUN_ID_PROPERTY = {
    "type": "string",
    "description": "Run identifier, for example 20261231-120000.",
}
_PROCESS_PROPERTY = {
    "type": "string",
    "description": "Process id returned by plan or execute.",
}
_LINES_PROPERTY = {
    "type": "integer",
    "description": "Number of last log lines to return (1 to 500).",
}


TOOLS = [
    Tool(
        name="diagnose",
        description=(
            "Checks that the repository and the orchestrator are ready to "
            "work. Returns the exit code and the diagnostic output."
        ),
        input_schema=schema(
            {
                "repo": REPO_PROPERTY,
                "orchestrator": ORCHESTRATOR_PROPERTY,
            },
            ["repo"],
        ),
        handler=tool_diagnose,
    ),
    Tool(
        name="plan",
        description=(
            "Only creates the work plan (--plan-only) for a request, without "
            "executing changes. Returns a process id at once; you must call "
            "process_status repeatedly until finished is true to get the "
            "run_id, then show the plan with read_plan before executing."
        ),
        input_schema=schema(
            {
                "repo": REPO_PROPERTY,
                "request": _REQUEST_PROPERTY,
                "orchestrator": ORCHESTRATOR_PROPERTY,
            },
            ["repo", "request"],
        ),
        handler=tool_plan,
    ),
    Tool(
        name="execute",
        description=(
            "Executes in the background a plan already approved by the "
            "person. It should only be called after the person has approved "
            "the plan; returns a process id that you must follow with "
            "process_status."
        ),
        input_schema=schema(
            {
                "repo": REPO_PROPERTY,
                "run_id": _RUN_ID_PROPERTY,
                "orchestrator": ORCHESTRATOR_PROPERTY,
            },
            ["repo", "run_id"],
        ),
        handler=tool_execute,
    ),
    Tool(
        name="process_status",
        description=(
            "Returns the status of a process launched with plan or execute: "
            "whether it has finished, its exit code, the detected run_id and "
            "the last lines of its log."
        ),
        input_schema=schema(
            {
                "process": _PROCESS_PROPERTY,
                "lines": _LINES_PROPERTY,
            },
            ["process"],
        ),
        handler=tool_process_status,
    ),
    Tool(
        name="list_runs",
        description=(
            "Lists the existing runs in the repository with their run_id, "
            "request, branch, progress and summary."
        ),
        input_schema=schema({"repo": REPO_PROPERTY}, ["repo"]),
        handler=tool_list_runs,
    ),
    Tool(
        name="read_plan",
        description=(
            "Returns the plan (issues.md) of a run that has already been "
            "planned."
        ),
        input_schema=schema(
            {
                "repo": REPO_PROPERTY,
                "run_id": _RUN_ID_PROPERTY,
            },
            ["repo", "run_id"],
        ),
        handler=tool_read_plan,
    ),
    Tool(
        name="read_report",
        description=(
            "Returns the report (report.md) of a run that has already "
            "finished."
        ),
        input_schema=schema(
            {
                "repo": REPO_PROPERTY,
                "run_id": _RUN_ID_PROPERTY,
            },
            ["repo", "run_id"],
        ),
        handler=tool_read_report,
    ),
]
