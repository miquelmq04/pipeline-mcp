import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.mcp.tools_keys import (
    TOOLS,
    launch_dialog,
    tool_keys_status,
    tool_prepare_env,
    tool_request_key,
)
from pipeline_mcp.mcp.protocol import ToolError


def _schema_of(tool) -> dict:
    if isinstance(tool, dict):
        candidates = list(tool.values())
    else:
        candidates = []
        for name in dir(tool):
            if name.startswith("_"):
                continue
            try:
                value = getattr(tool, name)
            except Exception:
                continue
            if not callable(value):
                candidates.append(value)
    for value in candidates:
        if isinstance(value, dict) and "properties" in value:
            return value
    raise AssertionError("Tool schema not found")


class TestKeysTools(unittest.TestCase):
    def test_keys_status_reads_pipeline_and_env_without_revealing_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "pipeline.json").write_text(
                json.dumps({"executor": {"key_env": "DEEPSEEK_API_KEY"}}),
                encoding="utf-8",
            )
            (repo / ".env").write_text("DEEPSEEK_API_KEY=supersecret\n", encoding="utf-8")
            result = tool_keys_status({"repo": tmp})
            entry = next(
                v for v in result["variables"] if v["name"] == "DEEPSEEK_API_KEY"
            )
            self.assertTrue(entry["in_env"])
            self.assertTrue(entry["defined"])
            self.assertNotIn("supersecret", json.dumps(result))

    def test_keys_status_without_pipeline_or_variables(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ToolError):
                tool_keys_status({"repo": tmp})
            result = tool_keys_status(
                {"repo": tmp, "variables": ["X_TEST_VAR"]}
            )
            self.assertEqual(
                [v["name"] for v in result["variables"]], ["X_TEST_VAR"]
            )

    def test_prepare_env_creates_gitignore_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = tool_prepare_env({"repo": tmp})
            self.assertTrue(first["added"])
            self.assertIn(
                ".env", (Path(tmp) / ".gitignore").read_text(encoding="utf-8")
            )
            second = tool_prepare_env({"repo": tmp})
            self.assertFalse(second["added"])

    def test_request_key_statuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "pipeline_mcp.mcp.tools_keys.launch_dialog",
                return_value=subprocess.CompletedProcess([], 0, "", ""),
            ) as mock:
                result = tool_request_key(
                    {"repo": tmp, "variable": "DEEPSEEK_API_KEY"}
                )
                self.assertEqual(result["status"], "saved")
                self.assertEqual(mock.call_args[0][1], "DEEPSEEK_API_KEY")
                self.assertEqual(
                    Path(mock.call_args[0][0]).resolve(), Path(tmp).resolve()
                )
            with patch(
                "pipeline_mcp.mcp.tools_keys.launch_dialog",
                return_value=subprocess.CompletedProcess([], 1, "", ""),
            ):
                result = tool_request_key(
                    {"repo": tmp, "variable": "DEEPSEEK_API_KEY"}
                )
                self.assertEqual(result["status"], "cancelled")
            message = "The key was not saved: git does not ignore .env"
            with patch(
                "pipeline_mcp.mcp.tools_keys.launch_dialog",
                return_value=subprocess.CompletedProcess([], 2, "", message),
            ):
                result = tool_request_key(
                    {"repo": tmp, "variable": "DEEPSEEK_API_KEY"}
                )
                self.assertEqual(result["status"], "error")
                self.assertEqual(result["message"], message)
            with patch(
                "pipeline_mcp.mcp.tools_keys.launch_dialog",
                side_effect=subprocess.TimeoutExpired([], 1),
            ):
                result = tool_request_key(
                    {"repo": tmp, "variable": "DEEPSEEK_API_KEY"}
                )
                self.assertEqual(result["status"], "error")

    def test_request_key_rejects_forbidden_variable_without_calling_dialog(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pipeline_mcp.mcp.tools_keys.launch_dialog") as mock:
                with self.assertRaises(ToolError):
                    tool_request_key(
                        {"repo": tmp, "variable": "ANTHROPIC_API_KEY"}
                    )
                mock.assert_not_called()

    def test_launch_dialog_uses_safe_subprocess(self):
        with patch("pipeline_mcp.mcp.tools_keys.subprocess.run") as mock_run:
            launch_dialog("R", "V")
            args, kwargs = mock_run.call_args
            self.assertEqual(
                args[0],
                [
                    sys.executable,
                    "-m",
                    "pipeline_mcp.mcp.key_dialog",
                    "--repo",
                    "R",
                    "--variable",
                    "V",
                ],
            )
            self.assertFalse(kwargs.get("shell", False))
            self.assertIs(kwargs["stdin"], subprocess.DEVNULL)

    def test_schemas_do_not_accept_key_values(self):
        tools = TOOLS.values() if isinstance(TOOLS, dict) else TOOLS
        for tool in tools:
            schema = _schema_of(tool)
            properties = schema.get("properties", {})
            for forbidden in ("value", "key", "secret"):
                self.assertNotIn(forbidden, properties)


if __name__ == "__main__":
    unittest.main()
