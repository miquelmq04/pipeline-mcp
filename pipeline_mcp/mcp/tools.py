from pipeline_mcp.mcp import tools_repo, tools_keys, tools_runs
from pipeline_mcp.mcp.protocol import Tool

NAMES = (
    "check_requirements",
    "create_initial_commit",
    "check_claude_session",
    "detect_tests",
    "write_config",
    "keys_status",
    "prepare_env",
    "request_key",
    "diagnose",
    "plan",
    "execute",
    "process_status",
    "list_runs",
    "read_plan",
    "read_report",
)


def all_tools() -> list[Tool]:
    tools = [
        *tools_repo.TOOLS,
        *tools_keys.TOOLS,
        *tools_runs.TOOLS,
    ]
    names = [tool.name for tool in tools]
    if len(set(names)) != len(names):
        raise RuntimeError("There are tools with a duplicate name.")
    return tools
