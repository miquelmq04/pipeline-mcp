import json
import subprocess
import sys
from pathlib import Path

from pipeline_mcp.core import environment, models
from pipeline_mcp.mcp.common import PROPIEDAD_REPO, esquema, ruta_repo
from pipeline_mcp.mcp.key_dialog import CANCELADA, GUARDADA, validar_variable
from pipeline_mcp.mcp.protocol import ErrorHerramienta, Herramienta

RAIZ_PROYECTO = str(Path(__file__).resolve().parents[2])
TIEMPO_DIALOGO = 600


def _configs_del_pipeline(repo: str) -> tuple[dict, dict] | None:
    try:
        texto = (Path(repo) / "pipeline.json").read_text(encoding="utf-8")
        datos = json.loads(texto)
    except (OSError, ValueError):
        return None
    if not isinstance(datos, dict):
        return None
    return (datos.get("planner") or {}, datos.get("executor") or {})


def herramienta_estado_claves(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    variables = argumentos.get("variables")
    configs = _configs_del_pipeline(repo)
    if (
        not isinstance(variables, list)
        or not variables
        or not all(isinstance(v, str) for v in variables)
    ):
        if configs is None:
            raise ErrorHerramienta(
                "No hay pipeline.json en el repositorio: escribe antes la configuración o pasa «variables»."
            )
        variables = models.variables_necesarias(*configs)
    estados = environment.estado_variables(variables, repo)
    aviso = environment.aviso_anthropic(models.usa_suscripcion(*configs)) if configs else ""
    return {
        "variables": [
            {
                "nombre": e.nombre,
                "definida": e.definida,
                "en_entorno": e.en_entorno,
                "en_env": e.en_env,
            }
            for e in estados
        ],
        "todas_definidas": all(e.definida for e in estados),
        "env_ignorado": environment.env_ignorado(repo),
        "aviso": aviso,
    }


def herramienta_preparar_env(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    anadido = environment.anadir_env_a_gitignore(repo)
    return {"anadido": anadido, "env_ignorado": environment.env_ignorado(repo)}


def lanzar_dialogo(repo: str, variable: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline_mcp.mcp.key_dialog",
            "--repo",
            repo,
            "--variable",
            variable,
        ],
        cwd=RAIZ_PROYECTO,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIEMPO_DIALOGO,
    )


def herramienta_pedir_clave(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    variable = str(argumentos["variable"]).strip()
    error = validar_variable(variable)
    if error:
        raise ErrorHerramienta(error)
    try:
        r = lanzar_dialogo(repo, variable)
    except subprocess.TimeoutExpired:
        return {
            "estado": "error",
            "variable": variable,
            "mensaje": "La ventana ha estado abierta demasiado tiempo y se ha cerrado.",
        }
    except OSError:
        return {
            "estado": "error",
            "variable": variable,
            "mensaje": "No se ha podido abrir la ventana.",
        }
    if r.returncode == GUARDADA:
        return {"estado": "guardada", "variable": variable}
    if r.returncode == CANCELADA:
        return {"estado": "cancelada", "variable": variable}
    return {
        "estado": "error",
        "variable": variable,
        "mensaje": (r.stderr or "").strip()[-500:] or "El diálogo ha fallado.",
    }


HERRAMIENTAS = [
    Herramienta(
        nombre="estado_claves",
        descripcion=(
            "Indica qué variables de entorno necesita el pipeline del repositorio y si ya están "
            "definidas, sin mostrar nunca sus valores. Si se omite «variables», las deduce de "
            "pipeline.json."
        ),
        esquema=esquema(
            {
                "repo": PROPIEDAD_REPO,
                "variables": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Nombres de variables a comprobar; si no se pasan, se deducen del pipeline.",
                },
            },
            ["repo"],
        ),
        funcion=herramienta_estado_claves,
    ),
    Herramienta(
        nombre="preparar_env",
        descripcion=(
            "Añade .env a .gitignore del repositorio para que las claves no se suban al control "
            "de versiones. Devuelve si se ha añadido la entrada y si .env queda ignorado."
        ),
        esquema=esquema({"repo": PROPIEDAD_REPO}, ["repo"]),
        funcion=herramienta_preparar_env,
    ),
    Herramienta(
        nombre="pedir_clave",
        descripcion=(
            "Abre una ventana en el ordenador de la persona para que escriba el valor de una "
            "variable de entorno. El agente nunca ve la clave y nunca debe pedírsela por el chat: "
            "usa esta herramienta. Devuelve un estado: guardada, cancelada o error."
        ),
        esquema=esquema(
            {
                "repo": PROPIEDAD_REPO,
                "variable": {
                    "type": "string",
                    "description": "Nombre de la variable de entorno que se quiere guardar.",
                },
            },
            ["repo", "variable"],
        ),
        funcion=herramienta_pedir_clave,
    ),
]
