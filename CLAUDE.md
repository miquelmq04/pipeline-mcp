# pipeline-mcp: MCP tools for the pipeline

## What it does
An MCP server (Model Context Protocol) with the tools each person's agent (Claude Code, Codex, Cursor…) uses to set up and run the planner + executor pipeline (`orquestrador.py` from the pipeline-setup skill, bundled in `pipeline_mcp/bundled/`) in any repository. The agent is the intermediary between the person and the system: it decides what to do and calls these tools, which work deterministically and are checked. There is no graphical interface.

## Structure
- `pipeline_mcp/__init__.py`: defines `__version__`, the single source of the version (used by `protocol.py` and `__main__.py`).
- `pipeline_mcp/core/`: holds logic without an interface, with tests: `requirements.py`, `models.py`, `config.py`, `environment.py` (`.env` and keys), `diagnostics.py` (doctor and `~/.pipeline-mcp.json` settings), `execution.py`, `state.py`; it is the base of the tools.
- `pipeline_mcp/bundled/`: a bundled, unmodified copy of `orquestrador.py` from the pipeline-setup skill (plus an `__init__.py` so it is packaged). Never edit it by hand; to update it, replace it with a newer copy from the skill.
- `pipeline_mcp/mcp/`: the MCP server.
  - `protocol.py`: JSON-RPC 2.0 over stdio, no dependencies, `Tool` and `ToolError`.
  - `instructions.py`: `INSTRUCTIONS`, the workflow and rules text sent in the `initialize` result (no imports).
  - `tools.py`: `NAMES` and `all_tools()`, the registry that joins `tools_repo.TOOLS`, `tools_keys.TOOLS` and `tools_runs.TOOLS`.
  - `tools_repo.py`, `tools_keys.py`, `tools_runs.py`: the tools by area.
  - `common.py`: shared schema helpers, `REPO_PROPERTY`, `ORCHESTRATOR_PROPERTY`, resolution of the orchestrator path, and `BUNDLED_ORCHESTRATOR` (absolute path of the bundled copy).
  - `key_dialog.py`: the tkinter key window, run as a subprocess.
  - `__main__.py`: entry point: `py -m pipeline_mcp.mcp`, or the `pipeline-mcp` command once installed; accepts `--version`, `--help` and `--orchestrator PATH`, which sets `PIPELINE_ORCHESTRATOR`.
- `tests/`: holds unittest tests (`test_*.py`); `tests/fake_orchestrator.py` imitates the real orchestrator so tests spend no tokens.
- `pipeline.json`: this repository's own pipeline config.
- `.claude/settings.json`: Claude Code project settings: permissions (tests and read-only git allowed, `git push` asks, `.env` reads and edits to the bundled orchestrator denied) and a Stop hook (`.claude/hooks/stop_tests.py`) that blocks finishing a turn while `py -m unittest -q` fails.
- `pyproject.toml`: setuptools packaging (`setuptools>=77`, MIT license via SPDX string and `LICENSE`), no dependencies; defines the `pipeline-mcp` command (`pipeline_mcp.mcp.__main__:main`) and only packages `pipeline_mcp*`, not `tests/`; its version must match `pipeline_mcp.__version__`.
- `README.md`: instructions for people outside the project (install with pipx/pip from https://github.com/miquelmq04/pipeline-mcp, registration in Claude Code, Codex and Cursor, usage).
- `LICENSE`: MIT.

## MCP protocol (stdio transport)
- One JSON-RPC 2.0 message per line on stdin and stdout, in UTF-8, with only messages on stdout and any logging on stderr.
- `initialize` replies `{"protocolVersion": <the client's, or "2025-06-18">, "capabilities": {"tools": {}}, "serverInfo": {"name": "pipeline", "version": <pipeline_mcp.__version__, currently "0.1.0">}, "instructions": INSTRUCTIONS}`, where `INSTRUCTIONS` (from `pipeline_mcp/mcp/instructions.py`) is the workflow and the rules of the pipeline-setup skill; MCP clients add it to the agent's context, so the agent does not need the skill installed.
- Notifications (no `id`, for example `notifications/initialized`) get no reply.
- `ping` → `{}`. `tools/list` → `{"tools": [{name, description, inputSchema}]}`.
- `tools/call` with `{name, arguments}` → `{"content": [{"type": "text", "text": <result JSON>}]}`; on failure the same shape with `"isError": true` and a clear message in English; it is not a JSON-RPC error.
- Unknown method → -32601; invalid JSON → -32700; unknown tool or missing arguments → result with `isError`.

## Tools
All receive `repo` when they need it and return a JSON dict. Descriptions are written for an agent (what it does, when to use it, what it returns).
- `check_requirements`, `create_initial_commit`: Python, git, git repo and first commit.
- `check_claude_session`: `claude auth status` → only `{"installed", "logged_in", "method"}`. It never returns the email or other account data.
- `detect_tests`, `write_config` (pipeline.json and, if missing, CLAUDE.md; does not overwrite pipeline.json unless `overwrite: true`).
- `keys_status`: which variables are needed and whether they are defined (yes/no, never values).
- `prepare_env`: adds .env to .gitignore if needed.
- `request_key`: opens on the person's computer a window with a masked field and writes the key to .env; it only tells the agent whether it was saved.
- `diagnose`: `orquestrador.py doctor`.
- `plan` / `execute`: launch `run --plan-only` / `execute <id>` in the background and return a process id at once; `process_status` says whether it finished, the exit code, the `run_id` and the last lines of output.
- `list_runs`, `read_plan`, `read_report`.

The path of `orquestrador.py` is resolved in this order: the `orchestrator` argument of the tools that use it, the `PIPELINE_ORCHESTRATOR` variable (also set by `--orchestrator`), `"orchestrator_path"` in `~/.pipeline-mcp.json`, and finally the bundled copy `pipeline_mcp/bundled/orquestrador.py`. If an explicitly given path does not exist, a `ToolError` is raised (no silent fallback). The file name `orquestrador.py` and its Catalan output (`Pla guardat a …`) belong to the external skill and are not translated.

## Conventions
- Python 3.13, standard library only. No dependencies added without agreement.
- External processes (git, claude, orquestrador.py) run with `subprocess` and an argument list, never `shell=True`.
- API keys never go through the agent: no tool receives them as an argument or returns them; the only way to store them is `request_key`, which asks the person in a local window (tkinter, `show='•'`) launched as a subprocess and writes them to the root `.env` only if git ignores it; they are never shown, logged or stored anywhere else.
- Never suggest the `ANTHROPIC_API_KEY` variable (for Anthropic use `PIPELINE_ANTHROPIC_KEY`).
- `plan` always with `--plan-only`; never `--yes`, `--pr`, push or merge.
- **Language: English.** The project language is English: tool names, functions, variables, messages, descriptions, comments, docstrings, tests and documentation are all in English (the only exceptions are `orquestrador.py`, including the bundled copy, and its Catalan output).
- Every new feature comes with its tests in `tests/`. The server tests talk to it over stdin/stdout as an MCP client would.
- When a tool is added or renamed, update `INSTRUCTIONS` in `pipeline_mcp/mcp/instructions.py` as well: `tests/test_instructions.py` checks that every tool in `NAMES` is mentioned and that every tool-like name in the text exists.

## Tests
py -m unittest -q
(On this machine `python` points to the Microsoft Store: always use `py`.)
