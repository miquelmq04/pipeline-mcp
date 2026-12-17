"""Comprobaciones de .gitignore y de variables de entorno (sin tkinter).

Nunca se devuelven ni se muestran los valores de las variables: solo si existen.
"""

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

_NOMBRE_VALIDO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def env_ignorado(raiz: str) -> bool | None:
    """True si git ignora .env, False si no, None si no se puede saber."""
    try:
        resultado = subprocess.run(
            ["git", "-C", raiz, "check-ignore", "-q", ".env"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return None
    if resultado.returncode == 0:
        return True
    if resultado.returncode == 1:
        return False
    return None


def anadir_env_a_gitignore(raiz: str) -> bool:
    """Añade .env a .gitignore (en UTF-8). Devuelve False si ya estaba."""
    ruta = Path(raiz) / ".gitignore"
    contenido = ruta.read_text(encoding="utf-8", errors="replace") if ruta.exists() else ""
    if any(linea.strip() in (".env", "/.env") for linea in contenido.splitlines()):
        return False
    separador = "\n" if contenido and not contenido.endswith("\n") else ""
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(contenido + separador + ".env\n")
    return True


def leer_nombres_env(raiz: str) -> set[str]:
    """Nombres de las variables con valor no vacío en el .env (nunca los valores)."""
    ruta = Path(raiz) / ".env"
    if not ruta.exists():
        return set()
    nombres: set[str] = set()
    for linea in ruta.read_text(encoding="utf-8", errors="replace").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        if linea.startswith("export "):
            linea = linea[len("export "):]
        nombre, _, valor = linea.partition("=")
        nombre = nombre.strip()
        valor = valor.strip().strip("'\"")
        if nombre and valor:
            nombres.add(nombre)
    return nombres


def guardar_claves_env(raiz: str, claves: dict[str, str]) -> list[str]:
    """Escribe las claves en el .env de la raíz si git ignora .env.

    Sustituye las líneas de las variables existentes y conserva el resto del
    archivo. Devuelve los nombres escritos. Nunca incluye valores en los
    mensajes (ni de error ni de otro tipo).
    """
    limpias: dict[str, str] = {}
    for nombre, valor in claves.items():
        valor = (valor or "").strip()
        if valor == "":
            continue
        nombre = nombre.strip()
        if not _NOMBRE_VALIDO.match(nombre):
            raise ValueError(f"Nombre de variable no válido: {nombre!r}")
        if "\n" in valor or "\r" in valor:
            raise ValueError(f"El valor de {nombre} contiene saltos de línea.")
        limpias[nombre] = valor
    if not limpias:
        return []
    if env_ignorado(raiz) is not True:
        raise ValueError("git no ignora .env: añade .env a .gitignore antes de guardar claves.")
    ruta = Path(raiz) / ".env"
    if ruta.exists():
        lineas = ruta.read_text(encoding="utf-8", errors="replace").splitlines()
    else:
        lineas = []
    escritas: set[str] = set()
    for i, linea in enumerate(lineas):
        s = linea.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        if s.startswith("export "):
            s = s[len("export "):]
        nombre = s.partition("=")[0].strip()
        if nombre in limpias:
            lineas[i] = f"{nombre}={limpias[nombre]}"
            escritas.add(nombre)
    for nombre in limpias:
        if nombre not in escritas:
            lineas.append(f"{nombre}={limpias[nombre]}")
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lineas) + "\n")
    return list(limpias.keys())


@dataclass(frozen=True)
class EstadoVariable:
    nombre: str
    en_entorno: bool
    en_env: bool

    @property
    def definida(self) -> bool:
        return self.en_entorno or self.en_env


def estado_variables(nombres: list[str], raiz: str, entorno=None) -> list[EstadoVariable]:
    entorno = os.environ if entorno is None else entorno
    en_archivo = leer_nombres_env(raiz) if raiz else set()
    return [
        EstadoVariable(nombre, bool(entorno.get(nombre)), nombre in en_archivo)
        for nombre in nombres
    ]


def aviso_anthropic(usa_suscripcion: bool, entorno=None) -> str:
    entorno = os.environ if entorno is None else entorno
    if usa_suscripcion and entorno.get("ANTHROPIC_API_KEY"):
        return (
            "Atención: la variable ANTHROPIC_API_KEY está definida. Claude Code la usaría "
            "en lugar de tu suscripción y te cobraría por API. Bórrala del entorno si "
            "quieres usar la suscripción."
        )
    return ""


def instrucciones_env(nombres: list[str]) -> str:
    if not nombres:
        return "No hace falta ninguna clave de API con los proveedores elegidos."
    lineas = "\n".join(f"{n}=pon_aquí_tu_clave" for n in nombres)
    return (
        "Crea un archivo llamado .env en la raíz del repositorio con una línea por variable:\n\n"
        f"{lineas}\n\n"
        "No lo subas nunca a git (debe estar en .gitignore). "
        "El asistente nunca lee ni muestra el valor de las claves, solo comprueba si existen."
    )
