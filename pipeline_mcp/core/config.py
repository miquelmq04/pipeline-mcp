import json
import sys
from pathlib import Path


def detect_test_command(root: str, platform: str | None = None) -> str:
    platform = platform or sys.platform
    p = Path(root)

    package_json = p / "package.json"
    if package_json.exists():
        data = None
        try:
            with open(package_json, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            scripts = data.get("scripts")
            if isinstance(scripts, dict):
                test = scripts.get("test")
                if isinstance(test, str) and test:
                    return "npm test"

    if (p / "pytest.ini").exists() or (p / "conftest.py").exists():
        return "pytest"

    pyproject = p / "pyproject.toml"
    if pyproject.exists():
        try:
            text = pyproject.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        if "[tool.pytest" in text:
            return "pytest"

    if (p / "go.mod").exists():
        return "go test ./..."

    if (p / "tests").is_dir() or any(p.glob("test_*.py")):
        if platform.startswith("win"):
            return "py -m unittest -q"
        return "python -m unittest -q"

    return ""


def default_prices() -> dict:
    return {
        "claude-opus-5-5": [4.0, 20.0],
        "claude-sonnet-5-5": [2.0, 10.0],
        "deepseek-v4-flash": [0.3, 1.2],
    }


def read_number(text: str, exclusive_minimum: bool = False) -> float | None:
    try:
        number = float(text.strip().replace(",", "."))
    except (ValueError, AttributeError):
        return None
    if number < 0:
        return None
    if exclusive_minimum and number <= 0:
        return None
    return number


ALLOWED_KEYS = ("provider", "model", "base_url", "key_env", "command", "max_tokens")

# DeepSeek reasons by default and the reasoning counts towards max_tokens: with the
# orchestrator's 8000 limit, large issues get cut off.
MAX_TOKENS_DEEPSEEK = 32000


def _clean_config(config: dict) -> dict:
    clean = {key: config[key] for key in ALLOWED_KEYS if key in config}
    if "max_tokens" not in clean and "api.deepseek.com" in str(clean.get("base_url", "")):
        clean["max_tokens"] = MAX_TOKENS_DEEPSEEK
    return clean


def build_pipeline(
    test_command: str,
    planner: dict,
    executor: dict,
    prices: dict,
    budget_usd: float,
    context_files: list[str] | None = None,
) -> dict:
    if context_files is None:
        context_files = ["CLAUDE.md", "README.md"]
    return {
        "test_command": test_command.strip(),
        "context_files": list(context_files),
        "planner": _clean_config(planner),
        "executor": _clean_config(executor),
        "prices_per_million": {
            model: [float(a), float(b)] for model, (a, b) in prices.items()
        },
        "max_issues": 8,
        "max_attempts": 3,
        "budget_usd": float(budget_usd),
    }


def pipeline_to_text(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def claude_md_template(project_name: str, test_command: str) -> str:
    command = test_command.strip() if test_command and test_command.strip() else "(write the test command here)"
    return (
        f"# {project_name}\n"
        "\n"
        "## What it does\n"
        "Describe in two or three sentences what the project does.\n"
        "\n"
        "## Structure\n"
        "Explain how the folders and main files are organised.\n"
        "\n"
        "## Conventions\n"
        "Note the code style, naming and rules to follow.\n"
        "\n"
        "## Tests\n"
        f"Test command: {command}\n"
    )


def pipeline_exists(root: str) -> bool:
    return (Path(root) / "pipeline.json").exists()


def claude_md_exists(root: str) -> bool:
    return (Path(root) / "CLAUDE.md").exists()


def write_files(
    root: str,
    pipeline_text: str,
    claude_md_text: str | None = None,
    overwrite: bool = False,
) -> list[str]:
    p = Path(root)
    pipeline_path = p / "pipeline.json"
    if pipeline_path.exists() and not overwrite:
        raise FileExistsError(str(pipeline_path))

    written = []
    with open(pipeline_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(pipeline_text)
    written.append(str(pipeline_path))

    if claude_md_text is not None:
        claude_md_path = p / "CLAUDE.md"
        if not claude_md_path.exists():
            with open(claude_md_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(claude_md_text)
            written.append(str(claude_md_path))

    return written
