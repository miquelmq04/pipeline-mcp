"""Stop hook: run the test suite before Claude Code finishes a turn.

If the tests fail, the stop is blocked and the failing output is sent back
to the agent so it keeps working. To avoid an endless loop, a second failure
in a row (stop_hook_active) only warns instead of blocking again.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TAIL_CHARS = 4000


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "-q"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if result.returncode == 0:
        return 0
    output = (result.stdout + result.stderr)[-TAIL_CHARS:]
    if payload.get("stop_hook_active"):
        print(json.dumps({"systemMessage": "Tests are still failing (py -m unittest -q)."}))
        return 0
    print(json.dumps({
        "decision": "block",
        "reason": "The test suite fails (py -m unittest -q). Fix it before finishing:\n\n" + output,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
