import json
import subprocess
import sys
from pathlib import Path

from pipeline_mcp.core import environment, models
from pipeline_mcp.mcp.common import PROPIEDAD_REPO, esquema, ruta_repo
from pipeline_mcp.mcp.key_dialog import CANCELADA, GUARDADA, validar_variable
from pipeline_mcp.mcp.protocol import ToolError, Tool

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
            raise ToolError(
                "No hay pipeline.json en el repositorio: escribe antes la configuración o pasa «variables»."
            )
        variables = models.required_variables(*configs)
    estados = environment.variables_status(variables, repo)
    aviso = environment.anthropic_warning(models.uses_subscription(*configs)) if configs else ""
    return {
        "variables": [
            {
                "nombre": e.name,
                "definida": e.defined,
                "en_entorno": e.in_environment,
                "en_env": e.in_env,
            }
            for e in estados
        ],
        "todas_definidas": all(e.defined for e in estados),
        "env_ignorado": environment.env_ignored(repo),
        "aviso": aviso,
    }


def herramienta_preparar_env(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    anadido = environment.add_env_to_gitignore(repo)
    return {"anadido": anadido, "env_ignorado": environment.env_ignored(repo)}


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
        raise ToolError(error)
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
    Tool(
        name="estado_claves",
        description=(
            "Indica qué variables de entorno necesita el pipeline del repositorio y si ya están "
            "definidas, sin mostrar nunca sus valores. Si se omite «variables», las deduce de "
            "pipeline.json."
        ),
        input_schema=esquema(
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
        handler=herramienta_estado_claves,
    ),
    Tool(
        name="preparar_env",
        description=(
            "Añade .env a .gitignore del repositorio para que las claves no se suban al control "
            "de versiones. Devuelve si se ha añadido la entrada y si .env queda ignorado."
        ),
        input_schema=esquema({"repo": PROPIEDAD_REPO}, ["repo"]),
        handler=herramienta_preparar_env,
    ),
    Tool(
        name="pedir_clave",
        description=(
            "Abre una ventana en el ordenador de la persona para que escriba el valor de una "
            "variable de entorno. El agente nunca ve la clave y nunca debe pedírsela por el chat: "
            "usa esta herramienta. Devuelve un estado: guardada, cancelada o error."
        ),
        input_schema=esquema(
            {
                "repo": PROPIEDAD_REPO,
                "variable": {
                    "type": "string",
                    "description": "Nombre de la variable de entorno que se quiere guardar.",
                },
            },
            ["repo", "variable"],
        ),
        handler=herramienta_pedir_clave,
    ),
]
