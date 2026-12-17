"""Imita la salida y los archivos de orquestrador.py para los tests (no gasta nada)."""

import json
import sys
from pathlib import Path

RUN_ID = "20261231-120000"


def main(argv: list[str]) -> int:
    accion = argv[0]
    raiz = Path(argv[argv.index("--repo") + 1])
    carpeta = raiz / ".pipeline" / RUN_ID
    if accion == "run":
        assert "--plan-only" in argv
        carpeta.mkdir(parents=True, exist_ok=True)
        estado = {"request": argv[1], "branch": f"ia/{RUN_ID}", "issues": [{"id": 1, "status": "pending"}]}
        (carpeta / "state.json").write_text(json.dumps(estado), encoding="utf-8")
        (carpeta / "issues.md").write_text("# Pla: prueba\n## #1 Primera issue\n", encoding="utf-8")
        print("Llegint el projecte i escrivint el pla…", flush=True)
        print(f"\nPla guardat a {carpeta / 'issues.md'}\n", flush=True)
        return 0
    if accion == "execute":
        estado = json.loads((carpeta / "state.json").read_text(encoding="utf-8"))
        estado["issues"][0]["status"] = "done"
        (carpeta / "state.json").write_text(json.dumps(estado), encoding="utf-8")
        (carpeta / "report.md").write_text("# Informe\nTotal: 0.01 $\n", encoding="utf-8")
        print("- #1 Primera issue\n    tests: ✓", flush=True)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
