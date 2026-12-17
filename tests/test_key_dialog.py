import contextlib
import importlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pipeline_mcp.mcp import key_dialog


def _git_repo():
    tmp = tempfile.TemporaryDirectory()
    subprocess.run(["git", "init", "-q"], cwd=tmp.name, check=True)
    return tmp


class TestKeyDialog(unittest.TestCase):
    def _clean_git_repo(self):
        tmp = _git_repo()
        self.addCleanup(tmp.cleanup)
        return tmp.name

    def _temporary(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return tmp.name

    def _run(self, repo, variable):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = key_dialog.main(["--repo", repo, "--variable", variable])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_saves_key_in_env(self):
        repo = self._clean_git_repo()

        with patch(
            "pipeline_mcp.mcp.key_dialog.ask_value", return_value="secret123"
        ):
            code, stdout, stderr = self._run(repo, "DEEPSEEK_API_KEY")

        self.assertEqual(code, 0)

        env = os.path.join(repo, ".env")
        self.assertTrue(os.path.exists(env))
        with open(env, encoding="utf-8") as f:
            self.assertIn("DEEPSEEK_API_KEY=secret123", f.read())

        gitignore = os.path.join(repo, ".gitignore")
        self.assertTrue(os.path.exists(gitignore))
        with open(gitignore, encoding="utf-8") as f:
            lines = [line.strip() for line in f.read().splitlines()]
        self.assertIn(".env", lines)

        self.assertEqual(stdout, "")
        self.assertNotIn("secret123", stderr)

    def test_cancelled_does_not_save_env(self):
        repo = self._clean_git_repo()

        with patch("pipeline_mcp.mcp.key_dialog.ask_value", return_value=None):
            code, _stdout, _stderr = self._run(repo, "DEEPSEEK_API_KEY")

        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(os.path.join(repo, ".env")))

    def test_error_if_not_git_repo(self):
        repo = self._temporary()

        with patch(
            "pipeline_mcp.mcp.key_dialog.ask_value", return_value="secret123"
        ):
            code, stdout, stderr = self._run(repo, "DEEPSEEK_API_KEY")

        self.assertEqual(code, 2)
        self.assertNotIn("secret123", stderr)
        self.assertNotIn("secret123", stdout)
        self.assertFalse(os.path.exists(os.path.join(repo, ".env")))

    def test_rejects_invalid_names_or_anthropic(self):
        repo = self._temporary()

        for variable in ("ANTHROPIC_API_KEY", "1MAL"):
            with self.subTest(variable=variable):
                with patch(
                    "pipeline_mcp.mcp.key_dialog.ask_value",
                    return_value="secret123",
                ) as mock_ask:
                    code, stdout, stderr = self._run(repo, variable)

                self.assertEqual(code, 2)
                mock_ask.assert_not_called()
                self.assertEqual(stdout, "")
                self.assertNotIn("secret123", stderr)

    def test_error_opening_window(self):
        repo = self._clean_git_repo()

        with patch(
            "pipeline_mcp.mcp.key_dialog.ask_value",
            side_effect=RuntimeError("no display"),
        ):
            code, stdout, stderr = self._run(repo, "DEEPSEEK_API_KEY")

        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("Could not open the window: RuntimeError", stderr)

    def test_importing_does_not_load_tkinter(self):
        if "tkinter" in sys.modules:
            self.skipTest("tkinter was already loaded")

        importlib.import_module("pipeline_mcp.mcp.key_dialog")
        self.assertNotIn("tkinter", sys.modules)


if __name__ == "__main__":
    unittest.main()
