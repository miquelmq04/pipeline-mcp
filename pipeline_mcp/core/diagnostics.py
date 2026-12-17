"""User settings and running `orquestrador.py doctor` (without tkinter)."""

import json
import subprocess
import sys
from pathlib import Path

SETTINGS_PATH = Path.home() / ".pipeline-wizard.json"


def load_settings(path: Path | None = None) -> dict:
    path = SETTINGS_PATH if path is None else Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(data: dict, path: Path | None = None) -> None:
    path = SETTINGS_PATH if path is None else Path(path)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def doctor_command(orchestrator_path: str, root: str, python: str | None = None) -> list[str]:
    return [python or sys.executable, orchestrator_path, "doctor", "--repo", root]


def run_doctor(
    orchestrator_path: str,
    root: str,
    python: str | None = None,
    timeout: int = 300,
) -> tuple[int | None, str]:
    if not orchestrator_path or not Path(orchestrator_path).is_file():
        return None, f"orquestrador.py not found at: {orchestrator_path}"
    try:
        result = subprocess.run(
            doctor_command(orchestrator_path, root, python),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=root or None,
        )
    except subprocess.TimeoutExpired:
        return None, "The diagnostics took too long and were cancelled."
    except (FileNotFoundError, OSError):
        return None, "Could not run Python."
    text = result.stdout or ""
    if result.stderr:
        text += "\n" + result.stderr
    return result.returncode, text
