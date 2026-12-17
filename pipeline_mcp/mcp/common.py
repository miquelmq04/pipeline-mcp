import os
from pathlib import Path

from pipeline_mcp.core.diagnostics import load_settings
from pipeline_mcp.mcp.protocol import ToolError

ORCHESTRATOR_VARIABLE = "PIPELINE_ORCHESTRATOR"
ORCHESTRATOR_SETTINGS_KEY = "orchestrator_path"

REPO_PROPERTY = {
    "type": "string",
    "description": "Absolute path of the repository folder.",
}
ORCHESTRATOR_PROPERTY = {
    "type": "string",
    "description": (
        "Path of orquestrador.py. Optional: if omitted, the PIPELINE_ORCHESTRATOR "
        "variable or ~/.pipeline-mcp.json is used."
    ),
}


def schema(properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": dict(properties),
        "required": list(required or []),
    }


def repo_path(arguments: dict) -> str:
    repo = arguments.get("repo")
    if not isinstance(repo, str) or not repo.strip():
        raise ToolError('Missing argument "repo" (repository path).')
    path = Path(repo.strip()).expanduser()
    if not path.is_dir():
        raise ToolError(f"Folder does not exist: {repo}")
    return str(path.resolve())


def _candidate(value) -> str | None:
    if isinstance(value, str):
        value = value.strip()
        if value:
            return value
    return None


def resolve_orchestrator(
    arguments: dict, env=None, settings_path=None
) -> str:
    if env is None:
        env = os.environ
    candidate = _candidate(arguments.get("orchestrator")) or _candidate(
        env.get(ORCHESTRATOR_VARIABLE)
    )
    if not candidate:
        settings = load_settings(settings_path) or {}
        candidate = _candidate(settings.get(ORCHESTRATOR_SETTINGS_KEY))
    if not candidate:
        raise ToolError(
            'Cannot find orquestrador.py: pass it in the "orchestrator" argument, '
            "set the PIPELINE_ORCHESTRATOR variable or save "
            '"orchestrator_path" in ~/.pipeline-mcp.json.'
        )
    path = Path(candidate).expanduser()
    if not path.is_file():
        raise ToolError(f"orquestrador.py not found at: {candidate}")
    return str(path.resolve())
