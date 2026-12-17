"""State shared between the wizard steps."""

from dataclasses import dataclass, field


def _default_planner() -> dict:
    return {"provider": "claude_cli", "model": "opus"}


def _default_executor() -> dict:
    return {
        "provider": "openai_compat",
        "model": "deepseek-v4-flash",
        "base_url": "https://api.deepseek.com",
        "key_env": "DEEPSEEK_API_KEY",
    }


def _default_prices() -> dict:
    return {
        "claude-opus-5-5": [4.0, 20.0],
        "claude-sonnet-5-5": [2.0, 10.0],
        "deepseek-v4-flash": [0.3, 1.2],
    }


@dataclass
class WizardState:
    """Data shared between the wizard steps.

    Never store API keys in this state.
    """

    repo_path: str = ""
    requirements_ok: bool = False
    repo_root: str = ""
    planner: dict = field(default_factory=_default_planner)
    executor: dict = field(default_factory=_default_executor)
    test_command: str = ""
    budget_usd: float = 3.0
    prices: dict = field(default_factory=_default_prices)
    orchestrator_path: str = ""

    def root(self) -> str:
        return self.repo_root or self.repo_path
