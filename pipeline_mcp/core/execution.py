"""Lanzar `run --plan-only` y `execute <id>` del orquestador y leer sus resultados.

Sin tkinter. La salida del proceso se entrega línea a línea mediante callbacks
llamados desde un hilo secundario: la interfaz debe pasarlas a su propio hilo.
"""

import json
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

ARCHIVOS_CONFIGURACION = ("pipeline.json", "CLAUDE.md", ".gitignore")

_RE_ID = re.compile(r"\.pipeline[\\/](\d{8}-\d{6})[\\/]")


def orden_run(ruta_orquestador: str, raiz: str, peticion: str, python: str | None = None) -> list[str]:
    """Siempre con --plan-only: el plan se aprueba en la interfaz, no en la terminal."""
    return [python or sys.executable, "-u", ruta_orquestador, "run", peticion, "--repo", raiz, "--plan-only"]


def orden_execute(ruta_orquestador: str, raiz: str, run_id: str, python: str | None = None) -> list[str]:
    return [python or sys.executable, "-u", ruta_orquestador, "execute", run_id, "--repo", raiz]


def extraer_run_id(texto: str) -> str | None:
    """Saca el id de la línea «Pla guardat a …/.pipeline/<id>/issues.md»."""
    encontrado = _RE_ID.search(texto)
    return encontrado.group(1) if encontrado else None


@dataclass(frozen=True)
class Ejecucion:
    run_id: str
    peticion: str
    rama: str
    total: int
    hechas: int
    fallidas: int
    pendientes: int

    @property
    def resumen(self) -> str:
        if self.pendientes == self.total:
            estado = "plan sin ejecutar"
        else:
            estado = f"{self.hechas}/{self.total} hechas"
            if self.fallidas:
                estado += f", {self.fallidas} fallidas"
        peticion = self.peticion if len(self.peticion) <= 60 else self.peticion[:57] + "…"
        return f"{self.run_id} · {estado} · {peticion}"


def listar_ejecuciones(raiz: str) -> list[Ejecucion]:
    """Ejecuciones de .pipeline/, de la más reciente a la más antigua."""
    carpeta = Path(raiz) / ".pipeline"
    if not carpeta.is_dir():
        return []
    resultado = []
    for estado in sorted(carpeta.glob("*/state.json"), reverse=True):
        try:
            datos = json.loads(estado.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        issues = datos.get("issues") or []
        estados = [i.get("status") for i in issues if isinstance(i, dict)]
        resultado.append(
            Ejecucion(
                run_id=estado.parent.name,
                peticion=str(datos.get("request", "")),
                rama=str(datos.get("branch", "")),
                total=len(estados),
                hechas=estados.count("done"),
                fallidas=estados.count("failed"),
                pendientes=estados.count("pending"),
            )
        )
    return resultado


def leer_archivo_ejecucion(raiz: str, run_id: str, nombre: str) -> str | None:
    """Lee issues.md o report.md de una ejecución. None si no existe."""
    ruta = Path(raiz) / ".pipeline" / run_id / nombre
    try:
        return ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def leer_presupuesto(raiz: str) -> float | None:
    """budget_usd del pipeline.json del repositorio, o None si no se puede leer."""
    try:
        datos = json.loads((Path(raiz) / "pipeline.json").read_text(encoding="utf-8"))
        return float(datos["budget_usd"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _git(raiz: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", "-C", raiz, *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30,
    )


def cambios_pendientes(raiz: str) -> list[str] | None:
    """Rutas con cambios sin commit (sin .pipeline/). None si git falla."""
    try:
        resultado = _git(raiz, "status", "--porcelain", "--untracked-files=all")
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return None
    if resultado.returncode != 0:
        return None
    rutas = []
    for linea in resultado.stdout.splitlines():
        ruta = linea[3:].strip().strip('"')
        if " -> " in ruta:
            ruta = ruta.split(" -> ", 1)[1]
        if ruta and not ruta.startswith(".pipeline/"):
            rutas.append(ruta)
    return rutas


def commit_configuracion(raiz: str, rutas: list[str]) -> tuple[bool, str]:
    """Hace commit solo de los archivos de configuración que estén entre `rutas`."""
    archivos = [r for r in rutas if r in ARCHIVOS_CONFIGURACION]
    if not archivos:
        return False, "No hay archivos de configuración pendientes."
    try:
        add = _git(raiz, "add", "--", *archivos)
        if add.returncode != 0:
            return False, add.stderr.strip() or "git add ha fallado."
        commit = _git(raiz, "commit", "-m", "Configura el pipeline director + ejecutor", "--", *archivos)
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return False, "No se ha podido ejecutar git."
    if commit.returncode != 0:
        return False, (commit.stderr or commit.stdout).strip() or "git commit ha fallado."
    return True, "Commit hecho: " + ", ".join(archivos)


class Proceso:
    """Proceso del orquestador con la salida leída línea a línea en un hilo."""

    def __init__(
        self,
        orden: list[str],
        cwd: str,
        al_linea: Callable[[str], None],
        al_terminar: Callable[[int | None], None],
    ) -> None:
        entorno = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        opciones = {}
        if sys.platform.startswith("win"):
            opciones["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._al_linea = al_linea
        self._al_terminar = al_terminar
        try:
            self.popen = subprocess.Popen(
                orden, cwd=cwd or None, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                env=entorno, **opciones,
            )
        except (FileNotFoundError, OSError) as e:
            self.popen = None
            al_linea(f"No se ha podido lanzar el proceso: {e}")
            al_terminar(None)
            return
        threading.Thread(target=self._leer, daemon=True).start()

    def _leer(self) -> None:
        assert self.popen and self.popen.stdout
        with self.popen.stdout:
            for linea in self.popen.stdout:
                self._al_linea(linea.rstrip("\n"))
        self._al_terminar(self.popen.wait())

    @property
    def activo(self) -> bool:
        return self.popen is not None and self.popen.poll() is None

    def cancelar(self) -> None:
        if self.activo:
            self.popen.terminate()
