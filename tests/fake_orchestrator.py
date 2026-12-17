"""Imitates the output and files of orquestrador.py for the tests (spends nothing)."""

import json
import sys
from pathlib import Path

# Its printed output and written files imitate orquestrador.py, which speaks Catalan,
# so those literals stay in Catalan on purpose.
RUN_ID = "20261231-120000"


def main(argv: list[str]) -> int:
    action = argv[0]
    root = Path(argv[argv.index("--repo") + 1])
    folder = root / ".pipeline" / RUN_ID
    if action == "run":
        assert "--plan-only" in argv
        folder.mkdir(parents=True, exist_ok=True)
        state = {"request": argv[1], "branch": f"ia/{RUN_ID}", "issues": [{"id": 1, "status": "pending"}]}
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
        (folder / "issues.md").write_text("# Pla: prueba\n## #1 Primera issue\n", encoding="utf-8")
        print("Llegint el projecte i escrivint el pla…", flush=True)
        print(f"\nPla guardat a {folder / 'issues.md'}\n", flush=True)
        return 0
    if action == "execute":
        state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
        state["issues"][0]["status"] = "done"
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
        (folder / "report.md").write_text("# Informe\nTotal: 0.01 $\n", encoding="utf-8")
        print("- #1 Primera issue\n    tests: ✓", flush=True)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
