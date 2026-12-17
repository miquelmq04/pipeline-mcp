"""Lógica de modelos para el asistente: preajustes, tipos de acceso y validación.

Este módulo no depende de tkinter: construye los dicts de configuración del
planner y del executor que acabarán en el pipeline.json, define los preajustes
ofrecidos en el paso 2 del asistente y valida las configuraciones resultantes.
"""

import re
from dataclasses import dataclass, field

ACCESO_SUSCRIPCION = "suscripcion"
ACCESO_ANTHROPIC = "anthropic"
ACCESO_OPENAI = "openai_compat"
ACCESO_CLI = "cli"

NOMBRES_ACCESO = {
    ACCESO_SUSCRIPCION: "Suscripción de Claude Code",
    ACCESO_ANTHROPIC: "API de Anthropic",
    ACCESO_OPENAI: "API compatible con OpenAI",
    ACCESO_CLI: "Otra orden (CLI)",
}

CLAVE_ANTHROPIC = "PIPELINE_ANTHROPIC_KEY"
CLAVE_PROHIBIDA = "ANTHROPIC_API_KEY"

_RE_VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class Preajuste:
    """Preajuste seleccionable en el paso 2 del asistente.

    Un ``config`` vacío significa «Personalizado».
    """

    nombre: str
    config: dict = field(default_factory=dict)
    pide_modelo: bool = False


PREAJUSTES_DIRECTORA = [
    Preajuste(
        "Suscripción de Claude Code · opus (recomendado)",
        {"provider": "claude_cli", "model": "opus"},
    ),
    Preajuste(
        "Suscripción de Claude Code · sonnet",
        {"provider": "claude_cli", "model": "sonnet"},
    ),
    Preajuste(
        "API de Anthropic · claude-opus-5-5",
        {
            "provider": "anthropic",
            "model": "claude-opus-5-5",
            "key_env": CLAVE_ANTHROPIC,
        },
    ),
    Preajuste(
        "API de Anthropic · claude-sonnet-5-5",
        {
            "provider": "anthropic",
            "model": "claude-sonnet-5-5",
            "key_env": CLAVE_ANTHROPIC,
        },
    ),
    Preajuste("Personalizado"),
]

PREAJUSTES_EJECUTORA = [
    Preajuste(
        "DeepSeek · deepseek-v4-flash (recomendado)",
        {
            "provider": "openai_compat",
            "model": "deepseek-v4-flash",
            "base_url": "https://api.deepseek.com",
            "key_env": "DEEPSEEK_API_KEY",
        },
    ),
    Preajuste(
        "OpenRouter (escribe el modelo)",
        {
            "provider": "openai_compat",
            "model": "",
            "base_url": "https://openrouter.ai/api/v1",
            "key_env": "OPENROUTER_API_KEY",
        },
        pide_modelo=True,
    ),
    Preajuste("Personalizado"),
]


def construir_config(
    acceso: str,
    modelo: str = "",
    base_url: str = "",
    key_env: str = "",
    orden: str = "",
) -> dict:
    """Construye el dict de configuración de un modelo según el tipo de acceso."""
    modelo = modelo.strip()
    base_url = base_url.strip()
    key_env = key_env.strip()
    orden = orden.strip()

    if acceso == ACCESO_SUSCRIPCION:
        return {"provider": "claude_cli", "model": modelo}
    if acceso == ACCESO_ANTHROPIC:
        return {
            "provider": "anthropic",
            "model": modelo,
            "key_env": CLAVE_ANTHROPIC,
        }
    if acceso == ACCESO_OPENAI:
        return {
            "provider": "openai_compat",
            "model": modelo,
            "base_url": base_url,
            "key_env": key_env,
        }
    if acceso == ACCESO_CLI:
        config = {"provider": "cli", "command": orden}
        if modelo:
            config["model"] = modelo
        return config
    raise ValueError(f"Tipo de acceso desconocido: {acceso!r}")


def acceso_de_config(config: dict) -> str:
    """Devuelve el tipo de acceso correspondiente a un dict de configuración."""
    provider = config.get("provider")
    if provider == "claude_cli":
        return ACCESO_SUSCRIPCION
    if provider == "anthropic":
        return ACCESO_ANTHROPIC
    if provider == "openai_compat":
        return ACCESO_OPENAI
    if provider == "cli":
        return ACCESO_CLI
    return ACCESO_SUSCRIPCION


def validar_config(config: dict) -> list[str]:
    """Valida un dict de configuración y devuelve la lista de errores."""
    errores: list[str] = []
    provider = config.get("provider")

    if provider in ("claude_cli", "anthropic", "openai_compat"):
        if not (config.get("model") or "").strip():
            errores.append("Falta el modelo.")
    elif provider == "cli":
        if not (config.get("command") or "").strip():
            errores.append("Falta la orden.")
    else:
        return ["Proveedor desconocido."]

    if provider == "openai_compat":
        if not (config.get("base_url") or "").strip():
            errores.append("Falta la URL base.")
        if not (config.get("key_env") or "").strip():
            errores.append("Falta el nombre de la variable de la clave.")

    key_env = (config.get("key_env") or "").strip()
    if key_env:
        if key_env == CLAVE_PROHIBIDA:
            errores.append(
                "No uses ANTHROPIC_API_KEY: usa PIPELINE_ANTHROPIC_KEY."
            )
        elif not _RE_VARIABLE.match(key_env):
            errores.append("El nombre de la variable no es válido.")

    return errores


def variables_necesarias(*configs: dict) -> list[str]:
    """Devuelve los nombres de variables de entorno necesarios, sin repetir."""
    variables = set()
    for config in configs:
        key_env = (config.get("key_env") or "").strip()
        if key_env:
            variables.add(key_env)
    return sorted(variables)


def usa_suscripcion(*configs: dict) -> bool:
    """Indica si alguna de las configuraciones usa la suscripción de Claude Code."""
    return any(config.get("provider") == "claude_cli" for config in configs)
