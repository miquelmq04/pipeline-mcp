"""Ajustes del usuario y ejecución de `orquestrador.py doctor` (sin tkinter)."""

import json
import subprocess
import sys
from pathlib import Path

RUTA_AJUSTES = Path.home() / ".pipeline-wizard.json"


def cargar_ajustes(ruta: Path | None = None) -> dict:
    ruta = RUTA_AJUSTES if ruta is None else Path(ruta)
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def guardar_ajustes(datos: dict, ruta: Path | None = None) -> None:
    ruta = RUTA_AJUSTES if ruta is None else Path(ruta)
    ruta.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")


def orden_doctor(ruta_orquestador: str, raiz: str, python: str | None = None) -> list[str]:
    return [python or sys.executable, ruta_orquestador, "doctor", "--repo", raiz]


def ejecutar_doctor(
    ruta_orquestador: str,
    raiz: str,
    python: str | None = None,
    timeout: int = 300,
) -> tuple[int | None, str]:
    if not ruta_orquestador or not Path(ruta_orquestador).is_file():
        return None, f"No se encuentra orquestrador.py en: {ruta_orquestador}"
    try:
        resultado = subprocess.run(
            orden_doctor(ruta_orquestador, raiz, python),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=raiz or None,
        )
    except subprocess.TimeoutExpired:
        return None, "El diagnóstico ha tardado demasiado y se ha cancelado."
    except (FileNotFoundError, OSError):
        return None, "No se ha podido ejecutar Python."
    texto = resultado.stdout or ""
    if resultado.stderr:
        texto += "\n" + resultado.stderr
    return resultado.returncode, texto
