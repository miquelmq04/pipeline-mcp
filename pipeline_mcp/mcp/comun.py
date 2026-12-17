import os
from pathlib import Path

from pipeline_mcp.logica.diagnostico import cargar_ajustes
from pipeline_mcp.mcp.protocolo import ErrorHerramienta

VARIABLE_ORQUESTRADOR = "PIPELINE_ORQUESTRADOR"
CLAVE_AJUSTES_ORQUESTRADOR = "ruta_orquestador"

PROPIEDAD_REPO = {
    "type": "string",
    "description": "Ruta absoluta de la carpeta del repositorio.",
}
PROPIEDAD_ORQUESTRADOR = {
    "type": "string",
    "description": (
        "Ruta de orquestrador.py. Opcional: si no se da, se usa la variable "
        "PIPELINE_ORQUESTRADOR o ~/.pipeline-wizard.json."
    ),
}


def esquema(propiedades: dict, requeridos: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": dict(propiedades),
        "required": list(requeridos or []),
    }


def ruta_repo(argumentos: dict) -> str:
    repo = argumentos.get("repo")
    if not isinstance(repo, str) or not repo.strip():
        raise ErrorHerramienta("Falta el argumento «repo» (ruta del repositorio).")
    p = Path(repo.strip()).expanduser()
    if not p.is_dir():
        raise ErrorHerramienta(f"La carpeta no existe: {repo}")
    return str(p.resolve())


def _candidato(valor) -> str | None:
    if isinstance(valor, str):
        valor = valor.strip()
        if valor:
            return valor
    return None


def resolver_orquestrador(
    argumentos: dict, entorno=None, ruta_ajustes=None
) -> str:
    if entorno is None:
        entorno = os.environ
    candidato = _candidato(argumentos.get("orquestrador")) or _candidato(
        entorno.get(VARIABLE_ORQUESTRADOR)
    )
    if not candidato:
        ajustes = cargar_ajustes(ruta_ajustes) or {}
        candidato = _candidato(ajustes.get(CLAVE_AJUSTES_ORQUESTRADOR))
    if not candidato:
        raise ErrorHerramienta(
            "No se sabe dónde está orquestrador.py: pásalo en el argumento "
            "«orquestrador», define la variable PIPELINE_ORQUESTRADOR o guarda "
            "«ruta_orquestador» en ~/.pipeline-wizard.json."
        )
    ruta = Path(candidato).expanduser()
    if not ruta.is_file():
        raise ErrorHerramienta(f"No se encuentra orquestrador.py en: {candidato}")
    return str(ruta.resolve())
