"""Model logic for the wizard: presets, access types and validation.

This module does not depend on tkinter: it builds the planner and executor
configuration dicts that end up in pipeline.json, defines the presets offered
in step 2 of the wizard and validates the resulting configurations.
"""

import re
from dataclasses import dataclass, field

ACCESS_SUBSCRIPTION = "subscription"
ACCESS_ANTHROPIC = "anthropic"
ACCESS_OPENAI = "openai_compat"
ACCESS_CLI = "cli"

ACCESS_NAMES = {
    ACCESS_SUBSCRIPTION: "Claude Code subscription",
    ACCESS_ANTHROPIC: "Anthropic API",
    ACCESS_OPENAI: "OpenAI-compatible API",
    ACCESS_CLI: "Other command (CLI)",
}

ANTHROPIC_KEY_VAR = "PIPELINE_ANTHROPIC_KEY"
FORBIDDEN_KEY_VAR = "ANTHROPIC_API_KEY"

_VARIABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class Preset:
    """Preset selectable in step 2 of the wizard.

    An empty ``config`` means "Custom".
    """

    name: str
    config: dict = field(default_factory=dict)
    asks_model: bool = False


PLANNER_PRESETS = [
    Preset(
        "Claude Code subscription · opus (recommended)",
        {"provider": "claude_cli", "model": "opus"},
    ),
    Preset(
        "Claude Code subscription · sonnet",
        {"provider": "claude_cli", "model": "sonnet"},
    ),
    Preset(
        "Anthropic API · claude-opus-5-5",
        {
            "provider": "anthropic",
            "model": "claude-opus-5-5",
            "key_env": ANTHROPIC_KEY_VAR,
        },
    ),
    Preset(
        "Anthropic API · claude-sonnet-5-5",
        {
            "provider": "anthropic",
            "model": "claude-sonnet-5-5",
            "key_env": ANTHROPIC_KEY_VAR,
        },
    ),
    Preset("Custom"),
]

EXECUTOR_PRESETS = [
    Preset(
        "DeepSeek · deepseek-v4-flash (recommended)",
        {
            "provider": "openai_compat",
            "model": "deepseek-v4-flash",
            "base_url": "https://api.deepseek.com",
            "key_env": "DEEPSEEK_API_KEY",
        },
    ),
    Preset(
        "OpenRouter (type the model)",
        {
            "provider": "openai_compat",
            "model": "",
            "base_url": "https://openrouter.ai/api/v1",
            "key_env": "OPENROUTER_API_KEY",
        },
        asks_model=True,
    ),
    Preset("Custom"),
]


def build_config(
    access: str,
    model: str = "",
    base_url: str = "",
    key_env: str = "",
    command: str = "",
) -> dict:
    """Build the configuration dict for a model according to the access type."""
    model = model.strip()
    base_url = base_url.strip()
    key_env = key_env.strip()
    command = command.strip()

    if access == ACCESS_SUBSCRIPTION:
        return {"provider": "claude_cli", "model": model}
    if access == ACCESS_ANTHROPIC:
        return {
            "provider": "anthropic",
            "model": model,
            "key_env": ANTHROPIC_KEY_VAR,
        }
    if access == ACCESS_OPENAI:
        return {
            "provider": "openai_compat",
            "model": model,
            "base_url": base_url,
            "key_env": key_env,
        }
    if access == ACCESS_CLI:
        config = {"provider": "cli", "command": command}
        if model:
            config["model"] = model
        return config
    raise ValueError(f"Unknown access type: {access!r}")


def access_from_config(config: dict) -> str:
    """Return the access type corresponding to a configuration dict."""
    provider = config.get("provider")
    if provider == "claude_cli":
        return ACCESS_SUBSCRIPTION
    if provider == "anthropic":
        return ACCESS_ANTHROPIC
    if provider == "openai_compat":
        return ACCESS_OPENAI
    if provider == "cli":
        return ACCESS_CLI
    return ACCESS_SUBSCRIPTION


def validate_config(config: dict) -> list[str]:
    """Validate a configuration dict and return the list of errors."""
    errors: list[str] = []
    provider = config.get("provider")

    if provider in ("claude_cli", "anthropic", "openai_compat"):
        if not (config.get("model") or "").strip():
            errors.append("Missing model.")
    elif provider == "cli":
        if not (config.get("command") or "").strip():
            errors.append("Missing command.")
    else:
        return ["Unknown provider."]

    if provider == "openai_compat":
        if not (config.get("base_url") or "").strip():
            errors.append("Missing base URL.")
        if not (config.get("key_env") or "").strip():
            errors.append("Missing key variable name.")

    key_env = (config.get("key_env") or "").strip()
    if key_env:
        if key_env == FORBIDDEN_KEY_VAR:
            errors.append(
                "Do not use ANTHROPIC_API_KEY: use PIPELINE_ANTHROPIC_KEY."
            )
        elif not _VARIABLE_RE.match(key_env):
            errors.append("The variable name is not valid.")

    return errors


def required_variables(*configs: dict) -> list[str]:
    """Return the names of the required environment variables, without duplicates."""
    variables = set()
    for config in configs:
        key_env = (config.get("key_env") or "").strip()
        if key_env:
            variables.add(key_env)
    return sorted(variables)


def uses_subscription(*configs: dict) -> bool:
    """Indicate whether any of the configurations uses the Claude Code subscription."""
    return any(config.get("provider") == "claude_cli" for config in configs)


# Temporary aliases for callers not yet translated; removed in a later issue.
ACCESO_SUSCRIPCION = ACCESS_SUBSCRIPTION
ACCESO_ANTHROPIC = ACCESS_ANTHROPIC
ACCESO_OPENAI = ACCESS_OPENAI
ACCESO_CLI = ACCESS_CLI
NOMBRES_ACCESO = ACCESS_NAMES
CLAVE_ANTHROPIC = ANTHROPIC_KEY_VAR
CLAVE_PROHIBIDA = FORBIDDEN_KEY_VAR
construir_config = build_config
acceso_de_config = access_from_config
validar_config = validate_config
variables_necesarias = required_variables
usa_suscripcion = uses_subscription
