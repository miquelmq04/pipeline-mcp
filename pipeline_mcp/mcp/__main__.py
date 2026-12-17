import argparse
import os
import sys

from pipeline_mcp import __version__
from pipeline_mcp.mcp.common import ORCHESTRATOR_VARIABLE
from pipeline_mcp.mcp.tools import all_tools
from pipeline_mcp.mcp.protocol import serve

DESCRIPTION = (
    "MCP server for the planner + executor pipeline. It gives your agent "
    "(Claude Code, Codex, Cursor…) the tools to configure and run "
    "orquestrador.py in any repository. It is not used by hand: the MCP "
    "agent starts it and talks to it over stdin/stdout."
)

EPILOG = (
    "orquestrador.py (from the pipeline-setup skill) is bundled with this "
    "package and is used by default. The --orchestrator option, the "
    "PIPELINE_ORCHESTRATOR environment variable or \"orchestrator_path\" in "
    "~/.pipeline-mcp.json are only needed to use another copy; they are "
    "checked in that order before the bundled copy.\n\n"
    "Registration example:\n"
    "  claude mcp add pipeline -s user -- pipeline-mcp\n\n"
    "With another copy of the orchestrator:\n"
    "  claude mcp add pipeline -s user -e "
    "PIPELINE_ORCHESTRATOR=/path/to/orquestrador.py -- pipeline-mcp"
)


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pipeline-mcp",
        description=DESCRIPTION,
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"pipeline-mcp {__version__}",
        help="Show the version and exit.",
    )
    parser.add_argument(
        "--orchestrator",
        metavar="PATH",
        help="Path of another copy of orquestrador.py (the bundled one is used by default); sets PIPELINE_ORCHESTRATOR for this server.",
    )
    return parser


def _reconfigure(stream, **options) -> None:
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(**options)


def main(argv: list[str] | None = None) -> None:
    args = create_parser().parse_args(argv)
    if args.orchestrator:
        os.environ[ORCHESTRATOR_VARIABLE] = args.orchestrator
    _reconfigure(sys.stdin, encoding="utf-8")
    _reconfigure(sys.stdout, encoding="utf-8", newline="\n")
    _reconfigure(sys.stderr, encoding="utf-8", errors="replace")
    serve(sys.stdin, sys.stdout, all_tools())


if __name__ == "__main__":
    main()
