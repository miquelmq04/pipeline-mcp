import unittest

from pipeline_mcp.core.state import WizardState


class WizardStateTests(unittest.TestCase):
    def test_defaults(self):
        state = WizardState()
        self.assertEqual(state.repo_path, "")
        self.assertIs(state.requirements_ok, False)
        self.assertEqual(state.repo_root, "")
        self.assertEqual(state.planner, {"provider": "claude_cli", "model": "opus"})
        self.assertEqual(state.executor["key_env"], "DEEPSEEK_API_KEY")
        self.assertEqual(state.budget_usd, 3.0)
        self.assertIn("deepseek-v4-flash", state.prices)
        self.assertEqual(state.orchestrator_path, "")

    def test_root_prefers_repo_root(self):
        state = WizardState(repo_path="a", repo_root="b")
        self.assertEqual(state.root(), "b")

    def test_root_falls_back_to_repo_path(self):
        state = WizardState(repo_path="a")
        self.assertEqual(state.root(), "a")

    def test_default_dicts_are_independent(self):
        state_a = WizardState()
        state_b = WizardState()
        state_a.planner["model"] = "other"
        self.assertEqual(state_b.planner, {"provider": "claude_cli", "model": "opus"})


if __name__ == "__main__":
    unittest.main()
