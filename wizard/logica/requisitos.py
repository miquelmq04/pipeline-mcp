import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Comprobacion:
    nombre: str
    ok: bool
    detalle: str


def comprobar_python(version: tuple | None = None) -> Comprobacion:
    v = tuple(version) if version is not None else tuple(sys.version_info[:3])
    texto = ".".join(str(x) for x in v[:3])
    if v[:2] >= (3, 10):
        return Comprobacion("Python", True, f"Python {texto}")
    return Comprobacion(
        "Python",
        False,
        f"Python {texto} es demasiado antiguo; hace falta 3.10 o superior.",
    )


def comprobar_git() -> Comprobacion:
    try:
        resultado = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return Comprobacion(
            "Git",
            False,
            "No se ha encontrado git. Instálalo desde https://git-scm.com y vuelve a comprobar.",
        )
    if resultado.returncode != 0:
        return Comprobacion("Git", False, "git no responde correctamente.")
    return Comprobacion("Git", True, resultado.stdout.strip())


def comprobar_carpeta(ruta: str) -> Comprobacion:
    if not ruta or not ruta.strip():
        return Comprobacion("Carpeta", False, "No se ha elegido ninguna carpeta.")
    if not Path(ruta).is_dir():
        return Comprobacion("Carpeta", False, f"La carpeta no existe: {ruta}")
    return Comprobacion("Carpeta", True, str(Path(ruta).resolve()))


def comprobar_repo_git(ruta: str) -> Comprobacion:
    try:
        resultado = subprocess.run(
            ["git", "-C", ruta, "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return Comprobacion("Repositorio git", False, "No se ha podido ejecutar git.")
    if resultado.returncode == 0 and resultado.stdout.strip() == "true":
        return Comprobacion("Repositorio git", True, "Es un repositorio git.")
    return Comprobacion(
        "Repositorio git",
        False,
        "La carpeta no es un repositorio git. Ejecuta «git init» en ella o elige otra carpeta.",
    )


def comprobar_primer_commit(ruta: str) -> Comprobacion:
    try:
        resultado = subprocess.run(
            ["git", "-C", ruta, "rev-parse", "--verify", "--quiet", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return Comprobacion("Primer commit", False, "No se ha podido ejecutar git.")
    if resultado.returncode == 0:
        return Comprobacion(
            "Primer commit", True, "El repositorio tiene al menos un commit."
        )
    return Comprobacion(
        "Primer commit",
        False,
        "El repositorio todavía no tiene ningún commit y el pipeline lo necesita "
        "(HEAD) para crear sus ramas. Pulsa «Crear commit inicial».",
    )


def crear_commit_inicial(ruta: str) -> tuple[bool, str]:
    try:
        resultado = subprocess.run(
            ["git", "-C", ruta, "commit", "--allow-empty", "-m", "Commit inicial"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return (False, "No se ha podido ejecutar git.")
    if resultado.returncode == 0:
        return (True, "Commit inicial creado.")
    error = (
        (resultado.stderr or "").strip()
        or (resultado.stdout or "").strip()
        or "git commit ha fallado."
    )
    return (False, error)


def obtener_raiz_repo(ruta: str) -> str:
    try:
        resultado = subprocess.run(
            ["git", "-C", ruta, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return ""
    if resultado.returncode != 0 or not resultado.stdout.strip():
        return ""
    return os.path.normpath(resultado.stdout.strip())


def comprobar_requisitos(ruta: str) -> list[Comprobacion]:
    py = comprobar_python()
    git = comprobar_git()
    carpeta = comprobar_carpeta(ruta)
    if git.ok and carpeta.ok:
        repo = comprobar_repo_git(ruta)
    else:
        repo = Comprobacion(
            "Repositorio git",
            False,
            "No se puede comprobar hasta que git y la carpeta estén bien.",
        )
    resultados = [py, git, carpeta, repo]
    if repo.ok:
        resultados.append(comprobar_primer_commit(ruta))
    return resultados


def todo_correcto(comprobaciones: list[Comprobacion]) -> bool:
    return bool(comprobaciones) and all(c.ok for c in comprobaciones)
