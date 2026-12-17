# pipeline-mcp

## What it is

pipeline-mcp is an MCP server that gives your coding agent (Claude Code, Codex, Cursor…) tools to set up and run the pipeline of `orquestrador.py` (from the pipeline-setup skill) in any repository.

The agent acts as your intermediary: the planner (a strong model) plans and reviews, and the executor (a cheap model) implements each issue.

There is no graphical interface and no dependencies: Python standard library only.

## How it works

The diagram shows who does what when you ask your agent for a feature.

```mermaid
flowchart TD
    you([You]) -->|"ask for a feature"| agent["Your agent<br/>Claude Code · Codex · Cursor"]
    agent -->|"MCP tools: plan, execute, process_status…"| mcp["pipeline-mcp"]
    mcp -->|"run --plan-only / execute"| orch["orquestrador.py"]
    orch --> planner["Planner<br/>strong model, e.g. Opus via subscription"]
    planner -->|"writes issues.md"| plan[/"Plan: small, detailed issues"/]
    plan -->|"you approve"| loop
    subgraph loop["For each issue"]
        direction TB
        executor["Executor<br/>cheap model, e.g. DeepSeek"] -->|"writes code"| tests{"Tests pass?"}
        tests -->|"yes"| review{"Planner reviews the diff"}
        tests -->|"no, retry with the error"| executor
        review -->|"changes requested"| executor
    end
    review -->|"approved"| branch[("Branch ia/&lt;id&gt; + report.md")]
    branch -->|"you review and merge"| main(["Your main branch"])
    key["request_key: local masked window"] -.->|"key goes straight to .env, never to the agent"| env[(".env")]
```

1. You ask your agent for a feature; it calls the pipeline-mcp tools.
2. The planner reads the repository and writes small, detailed issues.
3. You review and approve the plan.
4. For each issue the executor writes the code, the tests run and the planner reviews the diff; a failed issue is retried up to `max_attempts` times with the feedback.
5. Everything lands on a branch `ia/<id>` with `report.md` (cost included).
6. You review the branch and merge it yourself: the pipeline never pushes or merges.

When your agent connects, the server sends it these workflow instructions, so no extra skill is needed.

API keys go from a local masked window (`request_key`) straight to `.env` and never pass through the agent.

## Requirements

- Python 3.10 or later.
- tkinter for `request_key` (on Linux you may need the `python3-tk` package).
- git.
- An MCP-compatible agent.
- `orquestrador.py` (from the pipeline-setup skill) is bundled with the package; you only need your own copy to use a different version.
- For the planner: a Claude subscription with Claude Code installed and logged in, or an Anthropic API key in `PIPELINE_ANTHROPIC_KEY`. Always use `PIPELINE_ANTHROPIC_KEY` for Anthropic keys; never `ANTHROPIC_API_KEY`.
- For the executor: a DeepSeek key or another OpenAI-compatible provider.

## Installation

Recommended with pipx:

```bash
pipx install git+https://github.com/miquelmq04/pipeline-mcp
```

With pip:

```bash
pip install git+https://github.com/miquelmq04/pipeline-mcp
```

From a local clone:

```bash
pip install .
```

After installing you get the `pipeline-mcp` command; check it with:

```bash
pipeline-mcp --version
```

No `PYTHONPATH` is needed.

## Registering it in your agent

The orchestrator is bundled with the package, so the simplest registration needs no extra settings.

Claude Code:

```bash
claude mcp add pipeline -s user -- pipeline-mcp
```

Note for Windows PowerShell 5.1: a bare `--` is swallowed, so quote it:

```powershell
claude mcp add pipeline -s user '--' pipeline-mcp
```

Codex, in `~/.codex/config.toml`:

```toml
[mcp_servers.pipeline]
command = "pipeline-mcp"
```

Cursor, in `~/.cursor/mcp.json`:

```json
{"mcpServers": {"pipeline": {"command": "pipeline-mcp"}}}
```

### Using another copy of orquestrador.py

By default pipeline-mcp uses the copy of `orquestrador.py` bundled with the package. To use a different copy, point `PIPELINE_ORCHESTRATOR` at it:

```bash
claude mcp add pipeline -s user -e PIPELINE_ORCHESTRATOR=/path/to/orquestrador.py -- pipeline-mcp
```

In Codex add `env = { PIPELINE_ORCHESTRATOR = "/path/to/orquestrador.py" }` under `[mcp_servers.pipeline]`; in Cursor add `"env": {"PIPELINE_ORCHESTRATOR": "/path/to/orquestrador.py"}` next to `"command"`. You can also use `pipeline-mcp --orchestrator /path/to/orquestrador.py` or `"orchestrator_path"` in `~/.pipeline-mcp.json`. The order is: the `orchestrator` tool argument, `PIPELINE_ORCHESTRATOR`, `~/.pipeline-mcp.json`, then the bundled copy.

Note: the bundled orchestrator's own messages (for example `Pla guardat a …` in the `plan` output) are in Catalan.

## Tools

| Tool | What it does |
| --- | --- |
| `check_requirements` | Checks that the folder exists, is a git repository and has an initial commit; returns `all_ok`, `root`, `checks`. |
| `create_initial_commit` | Creates the first commit if it is missing; returns `created`, `message`. |
| `check_claude_session` | Whether Claude Code is installed and logged in, without account data; returns `installed`, `logged_in`, `method`. |
| `detect_tests` | Detects the project's test command; returns `test_command`, `found`. |
| `write_config` | Writes `pipeline.json` and, if missing, `CLAUDE.md`; does not overwrite `pipeline.json` unless `overwrite: true`; returns `written`, `required_variables`, `uses_subscription`. |
| `keys_status` | Which key variables are needed and whether they are defined, never their values. |
| `prepare_env` | Adds `.env` to `.gitignore` if needed; returns `added`, `env_ignored`. |
| `request_key` | Opens a local window with a masked field and saves the key to `.env`; returns status `saved`, `cancelled` or `error`. |
| `diagnose` | Runs `orquestrador.py doctor`; returns `exit_code`, `ok`, `output`. |
| `plan` | Launches `run --plan-only` in the background; returns `process`. |
| `execute` | Launches `execute <run_id>` in the background; returns `process`. |
| `process_status` | Finished, `exit_code`, `run_id` and `last_lines`. |
| `list_runs` | Lists the repository's runs. |
| `read_plan` | Returns the plan of a run. |
| `read_report` | Returns the report of a run. |

## How to work with it

> Set up the pipeline in C:/projects/my-app and plan: add CSV export to the customer list.

1. The agent checks the requirements and the Claude session.
2. It writes the configuration.
3. It prepares `.env` and asks for the key with `request_key` (you type it in the window).
4. It runs the diagnostics.
5. It plans.
6. You review the plan with the agent (`read_plan`).
7. It executes and you follow the process with `process_status`.
8. It reads the report.
9. You review the `ia/<id>` branch and merge it yourself.

## Security

- Keys never go through the agent: no tool receives or returns them; only `request_key` asks for them in a local window and writes them to `.env` if git ignores it.
- It always plans with `--plan-only`.
- It never pushes or merges; you do the merge.

## Approximate cost

In tests, between $0.01 and $0.30 of executor per feature; the planner's cost depends on whether you use subscription or API. `budget_usd` in `pipeline.json` sets a limit.

## Tips

- Ask for concrete features.
- Small issues work better.
- With DeepSeek, `write_config` already sets `max_tokens` 32000.

## Development

Run the tests with `py -m unittest -q` on Windows or `python -m unittest -q` elsewhere; no dependencies needed.

## License

MIT — see [LICENSE](LICENSE).
