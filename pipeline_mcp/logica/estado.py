"""Estado compartido entre los pasos del asistente."""

from dataclasses import dataclass, field


def _planner_por_defecto() -> dict:
    return {"provider": "claude_cli", "model": "opus"}


def _executor_por_defecto() -> dict:
    return {
        "provider": "openai_compat",
        "model": "deepseek-v4-flash",
        "base_url": "https://api.deepseek.com",
        "key_env": "DEEPSEEK_API_KEY",
    }


def _precios_por_defecto() -> dict:
    return {
        "claude-opus-5-5": [4.0, 20.0],
        "claude-sonnet-5-5": [2.0, 10.0],
        "deepseek-v4-flash": [0.3, 1.2],
    }


@dataclass
class EstadoAsistente:
    """Datos compartidos entre los pasos del asistente.

    No guardar nunca claves de API en este estado.
    """

    ruta_repo: str = ""
    requisitos_ok: bool = False
    raiz_repo: str = ""
    planner: dict = field(default_factory=_planner_por_defecto)
    executor: dict = field(default_factory=_executor_por_defecto)
    test_command: str = ""
    budget_usd: float = 3.0
    precios: dict = field(default_factory=_precios_por_defecto)
    ruta_orquestador: str = ""

    def raiz(self) -> str:
        return self.raiz_repo or self.ruta_repo
