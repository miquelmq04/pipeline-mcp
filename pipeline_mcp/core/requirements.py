import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def check_python(version: tuple | None = None) -> Check:
    v = tuple(version) if version is not None else tuple(sys.version_info[:3])
    text = ".".join(str(x) for x in v[:3])
    if v[:2] >= (3, 10):
        return Check("Python", True, f"Python {text}")
    return Check(
        "Python",
        False,
        f"Python {text} is too old; 3.10 or later is required.",
    )


def check_git() -> Check:
    try:
        result = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return Check(
            "Git",
            False,
            "git was not found. Install it from https://git-scm.com and check again.",
        )
    if result.returncode != 0:
        return Check("Git", False, "git is not responding correctly.")
    return Check("Git", True, result.stdout.strip())


def check_folder(path: str) -> Check:
    if not path or not path.strip():
        return Check("Folder", False, "No folder has been chosen.")
    if not Path(path).is_dir():
        return Check("Folder", False, f"The folder does not exist: {path}")
    return Check("Folder", True, str(Path(path).resolve()))


def check_git_repo(path: str) -> Check:
    try:
        result = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return Check("Git repository", False, "Could not run git.")
    if result.returncode == 0 and result.stdout.strip() == "true":
        return Check("Git repository", True, "It is a git repository.")
    return Check(
        "Git repository",
        False,
        'The folder is not a git repository. Run "git init" in it or choose another folder.',
    )


def check_first_commit(path: str) -> Check:
    try:
        result = subprocess.run(
            ["git", "-C", path, "rev-parse", "--verify", "--quiet", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return Check("First commit", False, "Could not run git.")
    if result.returncode == 0:
        return Check(
            "First commit", True, "The repository has at least one commit."
        )
    return Check(
        "First commit",
        False,
        "The repository has no commits yet and the pipeline needs one "
        "(HEAD) to create its branches. Create the initial commit.",
    )


def create_initial_commit(path: str) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            ["git", "-C", path, "commit", "--allow-empty", "-m", "Initial commit"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return (False, "Could not run git.")
    if result.returncode == 0:
        return (True, "Initial commit created.")
    error = (
        (result.stderr or "").strip()
        or (result.stdout or "").strip()
        or "git commit failed."
    )
    return (False, error)


def get_repo_root(path: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", path, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return ""
    if result.returncode != 0 or not result.stdout.strip():
        return ""
    return os.path.normpath(result.stdout.strip())


def check_requirements(path: str) -> list[Check]:
    py = check_python()
    git = check_git()
    folder = check_folder(path)
    if git.ok and folder.ok:
        repo = check_git_repo(path)
    else:
        repo = Check(
            "Git repository",
            False,
            "Cannot check until git and the folder are OK.",
        )
    results = [py, git, folder, repo]
    if repo.ok:
        results.append(check_first_commit(path))
    return results


def all_ok(checks: list[Check]) -> bool:
    return bool(checks) and all(c.ok for c in checks)
