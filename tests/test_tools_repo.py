import json
import subprocess
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.mcp.tools_repo import (
    TOOLS,
    tool_check_claude_session,
    tool_check_requirements,
    tool_create_initial_commit,
    tool_detect_tests,
    tool_write_config,
)
from pipeline_mcp.mcp.protocol import ToolError


@contextmanager
def _git_repo():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=str(repo),
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Test"], cwd=str(repo), check=True
        )
        subprocess.run(
            ["git", "config", "core.autocrlf", "false"],
            cwd=str(repo),
            check=True,
        )
        yield repo


def _config_args(repo: Path, **extra) -> dict:
    arguments = {
        "repo": str(repo),
        "planner": {"provider": "claude_cli", "model": "opus"},
        "executor": {
            "provider": "openai_compat",
            "model": "deepseek-v4-flash",
            "base_url": "https://api.deepseek.com",
            "key_env": "DEEPSEEK_API_KEY",
        },
    }
    arguments.update(extra)
    return arguments


class TestRepoTools(unittest.TestCase):
    def test_check_requirements_and_initial_commit(self):
        with _git_repo() as repo:
            arguments = {"repo": str(repo)}
            result = tool_check_requirements(arguments)
            self.assertFalse(result["all_ok"])
            self.assertEqual(result["root"], "")

            created = tool_create_initial_commit(arguments)
            self.assertTrue(created["created"])

            second = tool_create_initial_commit(arguments)
            self.assertFalse(second["created"])

            result = tool_check_requirements(arguments)
            self.assertTrue(result["all_ok"])
            self.assertTrue(result["root"])

    def test_create_initial_commit_outside_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ToolError):
                tool_create_initial_commit({"repo": tmp})

    def test_check_claude_session(self):
        output = '{"loggedIn": true, "authMethod": "claude.ai", "email": "person@example.com", "orgName": "Org"}'
        with patch(
            "pipeline_mcp.mcp.tools_repo.shutil.which", return_value="C:/claude.exe"
        ), patch("pipeline_mcp.mcp.tools_repo.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(
                [], 0, stdout=output, stderr=""
            )
            result = tool_check_claude_session({})
        self.assertEqual(
            result,
            {"installed": True, "logged_in": True, "method": "claude.ai"},
        )
        self.assertNotIn("person@example.com", json.dumps(result))
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["C:/claude.exe", "auth", "status"])
        self.assertFalse(kwargs.get("shell", False))

    def test_check_claude_session_without_session(self):
        with patch("pipeline_mcp.mcp.tools_repo.shutil.which", return_value=None):
            self.assertEqual(
                tool_check_claude_session({}),
                {"installed": False, "logged_in": False, "method": None},
            )
        with patch(
            "pipeline_mcp.mcp.tools_repo.shutil.which", return_value="C:/claude.exe"
        ), patch("pipeline_mcp.mcp.tools_repo.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(
                [], 0, stdout="not json", stderr=""
            )
            self.assertEqual(
                tool_check_claude_session({}),
                {"installed": True, "logged_in": False, "method": None},
            )
        with patch(
            "pipeline_mcp.mcp.tools_repo.shutil.which", return_value="C:/claude.exe"
        ), patch("pipeline_mcp.mcp.tools_repo.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(
                [], 0, stdout='{"loggedIn": false, "authMethod": "claude.ai"}', stderr=""
            )
            self.assertEqual(
                tool_check_claude_session({}),
                {"installed": True, "logged_in": False, "method": None},
            )

    def test_detect_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tests").mkdir()
            result = tool_detect_tests({"repo": tmp})
            self.assertTrue(result["found"])
            self.assertTrue(result["test_command"])

    def test_write_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            result = tool_write_config(
                _config_args(repo, test_command="pytest -q")
            )
            self.assertTrue((repo / "pipeline.json").exists())
            self.assertTrue((repo / "CLAUDE.md").exists())
            self.assertEqual(result["required_variables"], ["DEEPSEEK_API_KEY"])
            self.assertTrue(result["uses_subscription"])

            with self.assertRaises(ToolError):
                tool_write_config(
                    _config_args(repo, test_command="pytest -q")
                )

            result = tool_write_config(
                _config_args(repo, test_command="pytest -q", overwrite=True)
            )
            self.assertEqual(result["written"], ["pipeline.json"])

            anthropic_executor = {
                "provider": "openai_compat",
                "model": "deepseek-v4-flash",
                "base_url": "https://api.deepseek.com",
                "key_env": "ANTHROPIC_API_KEY",
            }
            with self.assertRaises(ToolError):
                tool_write_config(
                    _config_args(repo, executor=anthropic_executor)
                )

    def test_tool_names(self):
        self.assertEqual(
            [tool.name for tool in TOOLS],
            [
                "check_requirements",
                "create_initial_commit",
                "check_claude_session",
                "detect_tests",
                "write_config",
            ],
        )


if __name__ == "__main__":
    unittest.main()
