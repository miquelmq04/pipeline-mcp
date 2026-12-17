"""Checks for .gitignore and environment variables (without tkinter).

Variable values are never returned or shown: only whether they exist.
"""

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

_VALID_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def env_ignored(root: str) -> bool | None:
    """True if git ignores .env, False if not, None if it cannot be determined."""
    try:
        result = subprocess.run(
            ["git", "-C", root, "check-ignore", "-q", ".env"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    return None


def add_env_to_gitignore(root: str) -> bool:
    """Adds .env to .gitignore (in UTF-8). Returns False if it was already there."""
    path = Path(root) / ".gitignore"
    content = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    if any(line.strip() in (".env", "/.env") for line in content.splitlines()):
        return False
    separator = "\n" if content and not content.endswith("\n") else ""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content + separator + ".env\n")
    return True


def read_env_names(root: str) -> set[str]:
    """Names of the variables with a non-empty value in .env (never the values)."""
    path = Path(root) / ".env"
    if not path.exists():
        return set()
    names: set[str] = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        name, _, value = line.partition("=")
        name = name.strip()
        value = value.strip().strip("'\"")
        if name and value:
            names.add(name)
    return names


def save_keys_to_env(root: str, keys: dict[str, str]) -> list[str]:
    """Writes the keys to the .env at the root if git ignores .env.

    Replaces the lines of existing variables and keeps the rest of the file.
    Returns the names written. Never includes values in the messages (neither
    error nor any other kind).
    """
    clean: dict[str, str] = {}
    for name, value in keys.items():
        value = (value or "").strip()
        if value == "":
            continue
        name = name.strip()
        if not _VALID_NAME.match(name):
            raise ValueError(f"Invalid variable name: {name!r}")
        if "\n" in value or "\r" in value:
            raise ValueError(f"The value of {name} contains line breaks.")
        clean[name] = value
    if not clean:
        return []
    if env_ignored(root) is not True:
        raise ValueError("git does not ignore .env: add .env to .gitignore before saving keys.")
    path = Path(root) / ".env"
    if path.exists():
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    else:
        lines = []
    written: set[str] = set()
    for i, line in enumerate(lines):
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        if s.startswith("export "):
            s = s[len("export "):]
        name = s.partition("=")[0].strip()
        if name in clean:
            lines[i] = f"{name}={clean[name]}"
            written.add(name)
    for name in clean:
        if name not in written:
            lines.append(f"{name}={clean[name]}")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return list(clean.keys())


@dataclass(frozen=True)
class VariableStatus:
    name: str
    in_environment: bool
    in_env: bool

    @property
    def defined(self) -> bool:
        return self.in_environment or self.in_env


def variables_status(names: list[str], root: str, environ=None) -> list[VariableStatus]:
    environ = os.environ if environ is None else environ
    in_file = read_env_names(root) if root else set()
    return [
        VariableStatus(name, bool(environ.get(name)), name in in_file)
        for name in names
    ]


def anthropic_warning(uses_subscription: bool, environ=None) -> str:
    environ = os.environ if environ is None else environ
    if uses_subscription and environ.get("ANTHROPIC_API_KEY"):
        return (
            "Warning: the ANTHROPIC_API_KEY variable is set. Claude Code would use it "
            "instead of your subscription and bill you through the API. Remove it from "
            "the environment if you want to use the subscription."
        )
    return ""


def env_instructions(names: list[str]) -> str:
    if not names:
        return "No API key is needed with the chosen providers."
    lines = "\n".join(f"{n}=your_key_here" for n in names)
    return (
        "Create a file named .env at the root of the repository with one line per variable:\n\n"
        f"{lines}\n\n"
        "Never commit it to git (it must be in .gitignore). The wizard never reads or shows "
        "the key values, it only checks whether they exist."
    )


# Temporary aliases for callers not yet translated; removed in a later issue.
env_ignorado = env_ignored
anadir_env_a_gitignore = add_env_to_gitignore
leer_nombres_env = read_env_names
guardar_claves_env = save_keys_to_env
estado_variables = variables_status
aviso_anthropic = anthropic_warning
instrucciones_env = env_instructions
