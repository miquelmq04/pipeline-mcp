import json
import subprocess
import sys
from pathlib import Path

from pipeline_mcp.core import environment, models
from pipeline_mcp.mcp.common import REPO_PROPERTY, repo_path, schema
from pipeline_mcp.mcp.key_dialog import CANCELLED, SAVED, validate_variable
from pipeline_mcp.mcp.protocol import ToolError, Tool

PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
DIALOG_TIMEOUT = 600


def _pipeline_configs(repo: str) -> tuple[dict, dict] | None:
    try:
        text = (Path(repo) / "pipeline.json").read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return (data.get("planner") or {}, data.get("executor") or {})


def tool_keys_status(arguments: dict) -> dict:
    repo = repo_path(arguments)
    variables = arguments.get("variables")
    configs = _pipeline_configs(repo)
    if (
        not isinstance(variables, list)
        or not variables
        or not all(isinstance(v, str) for v in variables)
    ):
        if configs is None:
            raise ToolError(
                'There is no pipeline.json in the repository: write the configuration first or pass "variables".'
            )
        variables = models.required_variables(*configs)
    statuses = environment.variables_status(variables, repo)
    warning = environment.anthropic_warning(models.uses_subscription(*configs)) if configs else ""
    return {
        "variables": [
            {
                "name": status.name,
                "defined": status.defined,
                "in_environment": status.in_environment,
                "in_env": status.in_env,
            }
            for status in statuses
        ],
        "all_defined": all(status.defined for status in statuses),
        "env_ignored": environment.env_ignored(repo),
        "warning": warning,
    }


def tool_prepare_env(arguments: dict) -> dict:
    repo = repo_path(arguments)
    added = environment.add_env_to_gitignore(repo)
    return {"added": added, "env_ignored": environment.env_ignored(repo)}


def launch_dialog(repo: str, variable: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline_mcp.mcp.key_dialog",
            "--repo",
            repo,
            "--variable",
            variable,
        ],
        cwd=PROJECT_ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=DIALOG_TIMEOUT,
    )


def tool_request_key(arguments: dict) -> dict:
    repo = repo_path(arguments)
    variable = str(arguments["variable"]).strip()
    error = validate_variable(variable)
    if error:
        raise ToolError(error)
    try:
        result = launch_dialog(repo, variable)
    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "variable": variable,
            "message": "The window was open for too long and was closed.",
        }
    except OSError:
        return {
            "status": "error",
            "variable": variable,
            "message": "Could not open the window.",
        }
    if result.returncode == SAVED:
        return {"status": "saved", "variable": variable}
    if result.returncode == CANCELLED:
        return {"status": "cancelled", "variable": variable}
    return {
        "status": "error",
        "variable": variable,
        "message": (result.stderr or "").strip()[-500:] or "The dialog failed.",
    }


TOOLS = [
    Tool(
        name="keys_status",
        description=(
            "Tells which environment variables the repository pipeline needs and whether "
            "they are already defined, never showing their values. If 'variables' is "
            "omitted, it reads them from pipeline.json."
        ),
        input_schema=schema(
            {
                "repo": REPO_PROPERTY,
                "variables": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Variable names to check; if omitted, they are read from pipeline.json.",
                },
            },
            ["repo"],
        ),
        handler=tool_keys_status,
    ),
    Tool(
        name="prepare_env",
        description=(
            "Adds .env to the repository .gitignore so keys are not committed to version "
            "control. Returns whether the entry was added and whether .env is ignored."
        ),
        input_schema=schema({"repo": REPO_PROPERTY}, ["repo"]),
        handler=tool_prepare_env,
    ),
    Tool(
        name="request_key",
        description=(
            "Opens a window on the person's computer so they can type the value of an "
            "environment variable. The agent never sees the key and must never ask for it "
            "in the chat: use this tool instead. Returns a status: saved, cancelled or error."
        ),
        input_schema=schema(
            {
                "repo": REPO_PROPERTY,
                "variable": {
                    "type": "string",
                    "description": "Name of the environment variable to store.",
                },
            },
            ["repo", "variable"],
        ),
        handler=tool_request_key,
    ),
]
