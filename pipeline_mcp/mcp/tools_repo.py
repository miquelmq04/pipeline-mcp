import json
import shutil
import subprocess
from pathlib import Path

from pipeline_mcp.core import config, models, requirements
from pipeline_mcp.mcp.common import REPO_PROPERTY, repo_path, schema
from pipeline_mcp.mcp.protocol import Tool, ToolError


def tool_check_requirements(arguments: dict) -> dict:
    repo = str(arguments["repo"])
    checks = requirements.check_requirements(repo)
    all_ok = requirements.all_ok(checks)
    return {
        "all_ok": all_ok,
        "root": requirements.get_repo_root(repo) if all_ok else "",
        "checks": [
            {"name": check.name, "ok": check.ok, "detail": check.detail}
            for check in checks
        ],
    }


def tool_create_initial_commit(arguments: dict) -> dict:
    repo = repo_path(arguments)
    git_check = requirements.check_git_repo(repo)
    if not git_check.ok:
        raise ToolError(git_check.detail)
    if requirements.check_first_commit(repo).ok:
        return {"created": False, "message": "The repository already has commits."}
    ok, message = requirements.create_initial_commit(repo)
    if not ok:
        raise ToolError(message)
    return {"created": True, "message": message}


def tool_check_claude_session(arguments: dict) -> dict:
    path = shutil.which("claude")
    if path is None:
        return {"installed": False, "logged_in": False, "method": None}
    try:
        result = subprocess.run(
            [path, "auth", "status"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        raise ToolError('"claude auth status" did not respond in time.')
    except (FileNotFoundError, OSError):
        return {"installed": False, "logged_in": False, "method": None}
    try:
        data = json.loads(result.stdout)
    except (TypeError, ValueError):
        data = None
    if not isinstance(data, dict):
        return {"installed": True, "logged_in": False, "method": None}
    logged_in = data.get("loggedIn") is True
    method = data.get("authMethod") if logged_in else None
    if not isinstance(method, str):
        method = None
    return {"installed": True, "logged_in": logged_in, "method": method}


def tool_detect_tests(arguments: dict) -> dict:
    repo = repo_path(arguments)
    command = config.detect_test_command(repo)
    return {"test_command": command, "found": bool(command)}


def tool_write_config(arguments: dict) -> dict:
    repo = repo_path(arguments)
    planner = arguments["planner"]
    executor = arguments["executor"]
    if not isinstance(planner, dict) or not isinstance(executor, dict):
        raise ToolError("planner and executor must be objects.")
    for which, cfg in (("planner", planner), ("executor", executor)):
        errors = models.validate_config(cfg)
        if errors:
            raise ToolError(f"{which}: " + " ".join(errors))
    test_command = str(arguments.get("test_command") or "")
    budget = config.read_number(
        str(arguments.get("budget_usd", 3.0)), exclusive_minimum=True
    )
    if budget is None:
        raise ToolError("budget_usd must be a number greater than 0.")
    prices = arguments.get("prices") or config.default_prices()
    context_files = arguments.get("context_files")
    overwrite = arguments.get("overwrite") is True
    try:
        data = config.build_pipeline(
            test_command, planner, executor, prices, budget, context_files
        )
    except (TypeError, ValueError, AttributeError):
        raise ToolError(
            "Invalid prices: they must be {model: [input, output]} in dollars per million tokens."
        )
    project_name = str(arguments.get("project_name") or Path(repo).name)
    try:
        written = config.write_files(
            repo,
            config.pipeline_to_text(data),
            config.claude_md_template(project_name, test_command),
            overwrite,
        )
    except FileExistsError:
        raise ToolError(
            "pipeline.json already exists. Call again with overwrite: true only if the person wants to replace it."
        )
    return {
        "written": [Path(path).name for path in written],
        "required_variables": models.required_variables(planner, executor),
        "uses_subscription": models.uses_subscription(planner, executor),
    }


TOOLS: list[Tool] = [
    Tool(
        "check_requirements",
        "Checks the repository requirements: that the folder exists, that it is a git repository and that it has an initial commit. Use it before configuring the pipeline or when you need to know what is missing. Returns all_ok, root (the repository root if everything is correct) and checks (a list with name, ok and detail).",
        schema({"repo": REPO_PROPERTY}, ["repo"]),
        tool_check_requirements,
    ),
    Tool(
        "create_initial_commit",
        "Creates the initial commit in a git repository that has no commits yet. Use it when check_requirements reports that the first commit is missing; if the repository already has commits it does nothing. Returns created (true if the commit was created) and a message.",
        schema({"repo": REPO_PROPERTY}, ["repo"]),
        tool_create_initial_commit,
    ),
    Tool(
        "check_claude_session",
        "Checks whether the Claude CLI is installed and whether a session is logged in. Use it to know if a claude_cli provider can work with a subscription. Returns installed, logged_in and method (for example claude.ai), without personal data.",
        schema({}),
        tool_check_claude_session,
    ),
    Tool(
        "detect_tests",
        "Detects the repository test command (pytest, npm test, etc.). Use it to choose test_command before writing the configuration. Returns test_command (an empty string if none is detected) and found.",
        schema({"repo": REPO_PROPERTY}, ["repo"]),
        tool_detect_tests,
    ),
    Tool(
        "write_config",
        "Creates pipeline.json with the pipeline configuration and creates CLAUDE.md only if it does not exist. It does not overwrite pipeline.json unless overwrite: true is passed. For Anthropic over API it uses key_env PIPELINE_ANTHROPIC_KEY. Use it when you already have a valid planner and executor. Returns written (the files written), required_variables (the required key variables) and uses_subscription (whether a subscription is used).",
        schema(
            {
                "repo": REPO_PROPERTY,
                "test_command": {
                    "type": "string",
                    "description": "Command to run the project tests (for example pytest). If omitted, it is left empty.",
                },
                "planner": {
                    "type": "object",
                    "description": "Planner configuration: provider, model and, depending on the provider, base_url, key_env or command.",
                },
                "executor": {
                    "type": "object",
                    "description": "Executor configuration: provider, model and, depending on the provider, base_url, key_env or command.",
                },
                "budget_usd": {
                    "type": "number",
                    "description": "Maximum budget in dollars for each run; it must be greater than 0. Defaults to 3.0.",
                },
                "prices": {
                    "type": "object",
                    "description": "Prices per model in dollars per million tokens with the shape {model: [input, output]}.",
                },
                "context_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of context file paths to include in the pipeline.",
                },
                "project_name": {
                    "type": "string",
                    "description": "Project name for CLAUDE.md; defaults to the repository folder name.",
                },
                "overwrite": {
                    "type": "boolean",
                    "description": "If true, it replaces pipeline.json if it already exists. CLAUDE.md is never overwritten.",
                },
            },
            ["repo", "planner", "executor"],
        ),
        tool_write_config,
    ),
]
