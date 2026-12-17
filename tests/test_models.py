"""Tests for the wizard model logic."""

import unittest

from pipeline_mcp.core.models import (
    ACCESS_ANTHROPIC,
    ACCESS_CLI,
    ACCESS_NAMES,
    ACCESS_OPENAI,
    ACCESS_SUBSCRIPTION,
    ANTHROPIC_KEY_VAR,
    EXECUTOR_PRESETS,
    FORBIDDEN_KEY_VAR,
    PLANNER_PRESETS,
    Preset,
    access_from_config,
    build_config,
    required_variables,
    uses_subscription,
    validate_config,
)

try:
    from pipeline_mcp.core.state import WizardState
except ImportError:  # pragma: no cover
    from pipeline_mcp.core.state import WizardState


class TestConstants(unittest.TestCase):
    def test_access_names(self):
        self.assertEqual(
            set(ACCESS_NAMES),
            {
                ACCESS_SUBSCRIPTION,
                ACCESS_ANTHROPIC,
                ACCESS_OPENAI,
                ACCESS_CLI,
            },
        )
        self.assertEqual(ANTHROPIC_KEY_VAR, "PIPELINE_ANTHROPIC_KEY")
        self.assertEqual(FORBIDDEN_KEY_VAR, "ANTHROPIC_API_KEY")


class TestBuildConfig(unittest.TestCase):
    def test_subscription(self):
        config = build_config(ACCESS_SUBSCRIPTION, model="  opus  ")
        self.assertEqual(config, {"provider": "claude_cli", "model": "opus"})

    def test_anthropic_forces_key(self):
        config = build_config(
            ACCESS_ANTHROPIC,
            model=" claude-opus-5-5 ",
            key_env="OTHER_KEY",
        )
        self.assertEqual(
            config,
            {
                "provider": "anthropic",
                "model": "claude-opus-5-5",
                "key_env": "PIPELINE_ANTHROPIC_KEY",
            },
        )

    def test_openai_compat(self):
        config = build_config(
            ACCESS_OPENAI,
            model=" deepseek-v4-flash ",
            base_url=" https://api.deepseek.com ",
            key_env=" DEEPSEEK_API_KEY ",
        )
        self.assertEqual(
            config,
            {
                "provider": "openai_compat",
                "model": "deepseek-v4-flash",
                "base_url": "https://api.deepseek.com",
                "key_env": "DEEPSEEK_API_KEY",
            },
        )

    def test_cli_without_model(self):
        config = build_config(ACCESS_CLI, command="  my-cli --code  ")
        self.assertEqual(config, {"provider": "cli", "command": "my-cli --code"})
        self.assertNotIn("model", config)

    def test_cli_with_model(self):
        config = build_config(ACCESS_CLI, model=" m1 ", command="my-cli")
        self.assertEqual(
            config,
            {"provider": "cli", "command": "my-cli", "model": "m1"},
        )

    def test_unknown_access(self):
        with self.assertRaises(ValueError):
            build_config("unknown", model="x")


class TestAccessFromConfig(unittest.TestCase):
    def test_round_trip(self):
        cases = [
            (ACCESS_SUBSCRIPTION, {"model": "opus"}),
            (ACCESS_ANTHROPIC, {"model": "claude-opus-5-5"}),
            (
                ACCESS_OPENAI,
                {
                    "model": "deepseek-v4-flash",
                    "base_url": "https://api.deepseek.com",
                    "key_env": "DEEPSEEK_API_KEY",
                },
            ),
            (ACCESS_CLI, {"command": "my-cli"}),
        ]
        for access, kwargs in cases:
            with self.subTest(access=access):
                config = build_config(access, **kwargs)
                self.assertEqual(access_from_config(config), access)

    def test_unknown_provider_returns_subscription(self):
        self.assertEqual(
            access_from_config({"provider": "weird"}), ACCESS_SUBSCRIPTION
        )


class TestValidateConfig(unittest.TestCase):
    def test_presets_valid_except_openrouter(self):
        for preset in PLANNER_PRESETS:
            if not preset.config:
                continue
            with self.subTest(preset=preset.name):
                self.assertEqual(validate_config(preset.config), [])

        for preset in EXECUTOR_PRESETS:
            if not preset.config or preset.asks_model:
                continue
            with self.subTest(preset=preset.name):
                self.assertEqual(validate_config(preset.config), [])

        openrouter = EXECUTOR_PRESETS[1]
        self.assertTrue(openrouter.asks_model)
        self.assertEqual(validate_config(openrouter.config), ["Missing model."])

    def test_empty_model(self):
        for provider in ("claude_cli", "anthropic", "openai_compat"):
            with self.subTest(provider=provider):
                config = {"provider": provider, "model": ""}
                self.assertIn("Missing model.", validate_config(config))

    def test_openai_compat_missing_fields(self):
        errors = validate_config(
            {"provider": "openai_compat", "model": "m", "base_url": "", "key_env": ""}
        )
        self.assertIn("Missing base URL.", errors)
        self.assertIn("Missing key variable name.", errors)

    def test_cli_without_command(self):
        self.assertIn("Missing command.", validate_config({"provider": "cli"}))

    def test_invalid_variable_name(self):
        errors = validate_config(
            {
                "provider": "openai_compat",
                "model": "m",
                "base_url": "https://x",
                "key_env": "1 BAD",
            }
        )
        self.assertEqual(errors, ["The variable name is not valid."])

    def test_forbidden_key(self):
        errors = validate_config(
            {
                "provider": "openai_compat",
                "model": "m",
                "base_url": "https://x",
                "key_env": "ANTHROPIC_API_KEY",
            }
        )
        self.assertEqual(
            errors, ["Do not use ANTHROPIC_API_KEY: use PIPELINE_ANTHROPIC_KEY."]
        )

    def test_unknown_provider(self):
        self.assertEqual(
            validate_config({"provider": "weird"}), ["Unknown provider."]
        )


class TestVariablesAndPresets(unittest.TestCase):
    def test_required_variables_default(self):
        state = WizardState()
        self.assertEqual(
            required_variables(state.planner, state.executor),
            ["DEEPSEEK_API_KEY"],
        )

    def test_required_variables_unique_and_sorted(self):
        configs = [
            {"provider": "openai_compat", "key_env": "Z_KEY"},
            {"provider": "openai_compat", "key_env": "A_KEY"},
            {"provider": "openai_compat", "key_env": "Z_KEY"},
            {"provider": "claude_cli"},
        ]
        self.assertEqual(required_variables(*configs), ["A_KEY", "Z_KEY"])

    def test_uses_subscription(self):
        cli = build_config(ACCESS_SUBSCRIPTION, model="opus")
        api = build_config(ACCESS_ANTHROPIC, model="claude-opus-5-5")
        self.assertTrue(uses_subscription(cli))
        self.assertTrue(uses_subscription(api, cli))
        self.assertFalse(uses_subscription(api))
        self.assertFalse(uses_subscription())

    def test_no_preset_suggests_forbidden_key(self):
        for preset in PLANNER_PRESETS + EXECUTOR_PRESETS:
            with self.subTest(preset=preset.name):
                self.assertNotIn("ANTHROPIC_API_KEY", repr(preset.config))
                self.assertNotIn("ANTHROPIC_API_KEY", preset.name)

    def test_default_presets_match_state(self):
        state = WizardState()
        self.assertEqual(PLANNER_PRESETS[0].config, state.planner)
        self.assertEqual(EXECUTOR_PRESETS[0].config, state.executor)

    def test_custom_preset_has_empty_config(self):
        self.assertEqual(PLANNER_PRESETS[-1], Preset("Custom"))
        self.assertEqual(EXECUTOR_PRESETS[-1].config, {})


if __name__ == "__main__":
    unittest.main()
