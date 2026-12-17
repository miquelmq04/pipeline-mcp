import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.core.diagnostics import (
    doctor_command,
    load_settings,
    run_doctor,
    save_settings,
)
from pipeline_mcp.core.environment import (
    add_env_to_gitignore,
    anthropic_warning,
    env_ignored,
    env_instructions,
    read_env_names,
    save_keys_to_env,
    variables_status,
)


def _cp(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class EnvIgnoredTests(unittest.TestCase):
    @patch("pipeline_mcp.core.environment.subprocess.run")
    def test_codes(self, run):
        for code, expected in ((0, True), (1, False), (128, None)):
            run.return_value = _cp(code)
            self.assertIs(env_ignored("R"), expected)
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["git", "-C", "R", "check-ignore", "-q", ".env"])
        self.assertFalse(kwargs.get("shell", False))

    @patch("pipeline_mcp.core.environment.subprocess.run", side_effect=FileNotFoundError())
    def test_without_git(self, run):
        self.assertIsNone(env_ignored("R"))


class GitignoreTests(unittest.TestCase):
    def test_creates_gitignore(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(add_env_to_gitignore(tmp))
            self.assertEqual((Path(tmp) / ".gitignore").read_text(encoding="utf-8"), ".env\n")

    def test_adds_without_trailing_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".gitignore"
            path.write_text("node_modules", encoding="utf-8")
            self.assertTrue(add_env_to_gitignore(tmp))
            self.assertEqual(path.read_text(encoding="utf-8"), "node_modules\n.env\n")

    def test_already_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".gitignore"
            path.write_text("a\n.env\n", encoding="utf-8")
            self.assertFalse(add_env_to_gitignore(tmp))
            self.assertEqual(path.read_text(encoding="utf-8"), "a\n.env\n")


class VariablesTests(unittest.TestCase):
    def test_read_env_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("# c\nA=1\nexport B='2'\nC=\n", encoding="utf-8")
            self.assertEqual(read_env_names(tmp), {"A", "B"})

    def test_variables_status_without_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("B=other_secret\n", encoding="utf-8")
            res = variables_status(["A", "B", "Z"], tmp, environ={"A": "secret"})
            self.assertEqual([(v.name, v.in_environment, v.in_env) for v in res],
                             [("A", True, False), ("B", False, True), ("Z", False, False)])
            self.assertEqual([v.defined for v in res], [True, True, False])
            self.assertNotIn("secret", repr(res))

    def test_anthropic_warning(self):
        self.assertTrue(anthropic_warning(True, {"ANTHROPIC_API_KEY": "x"}))
        self.assertEqual(anthropic_warning(False, {"ANTHROPIC_API_KEY": "x"}), "")
        self.assertEqual(anthropic_warning(True, {}), "")

    def test_instructions(self):
        text = env_instructions(["DEEPSEEK_API_KEY"])
        self.assertIn("DEEPSEEK_API_KEY=", text)
        self.assertNotIn("ANTHROPIC_API_KEY", text)
        self.assertIn("No API key is needed", env_instructions([]))


class SaveKeysToEnvTests(unittest.TestCase):
    def test_creates_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pipeline_mcp.core.environment.env_ignored", return_value=True):
                self.assertEqual(save_keys_to_env(tmp, {"A": "  v1  ", "B": ""}), ["A"])
            self.assertEqual((Path(tmp) / ".env").read_text(encoding="utf-8"), "A=v1\n")

    def test_replaces_and_keeps_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text(
                "# comment\nexport A=old\nOTHER=x\n\n# end\n", encoding="utf-8"
            )
            with patch("pipeline_mcp.core.environment.env_ignored", return_value=True):
                self.assertEqual(
                    save_keys_to_env(tmp, {"A": "new", "B": "b"}), ["A", "B"]
                )
            self.assertEqual(
                (Path(tmp) / ".env").read_text(encoding="utf-8"),
                "# comment\nA=new\nOTHER=x\n\n# end\nB=b\n",
            )

    def test_not_ignored(self):
        for value in (False, None):
            with tempfile.TemporaryDirectory() as tmp:
                with patch("pipeline_mcp.core.environment.env_ignored", return_value=value):
                    with self.assertRaises(ValueError) as ctx:
                        save_keys_to_env(tmp, {"A": "secret"})
                self.assertFalse((Path(tmp) / ".env").exists())
                self.assertNotIn("secret", str(ctx.exception))
                with patch("pipeline_mcp.core.environment.env_ignored", return_value=value):
                    (Path(tmp) / ".env").write_text("X=1\n", encoding="utf-8")
                    with self.assertRaises(ValueError):
                        save_keys_to_env(tmp, {"A": "secret"})
                self.assertEqual((Path(tmp) / ".env").read_text(encoding="utf-8"), "X=1\n")

    def test_line_break(self):
        for value in ("sec\nret", "sec\rret"):
            with tempfile.TemporaryDirectory() as tmp:
                with patch("pipeline_mcp.core.environment.env_ignored", return_value=True):
                    with self.assertRaises(ValueError) as ctx:
                        save_keys_to_env(tmp, {"A": value})
                self.assertFalse((Path(tmp) / ".env").exists())
                self.assertNotIn("sec", str(ctx.exception))
                self.assertNotIn("ret", str(ctx.exception))
                with patch("pipeline_mcp.core.environment.env_ignored", return_value=True):
                    (Path(tmp) / ".env").write_text("X=1\n", encoding="utf-8")
                    with self.assertRaises(ValueError):
                        save_keys_to_env(tmp, {"A": value})
                self.assertEqual((Path(tmp) / ".env").read_text(encoding="utf-8"), "X=1\n")

    def test_invalid_name(self):
        for name in ("1A", "A B"):
            with tempfile.TemporaryDirectory() as tmp:
                with patch("pipeline_mcp.core.environment.env_ignored", return_value=True):
                    with self.assertRaises(ValueError):
                        save_keys_to_env(tmp, {name: "x"})
                self.assertFalse((Path(tmp) / ".env").exists())

    def test_all_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pipeline_mcp.core.environment.env_ignored", return_value=False):
                self.assertEqual(save_keys_to_env(tmp, {"A": "", "B": "   "}), [])
            self.assertFalse((Path(tmp) / ".env").exists())


class DiagnosticsTests(unittest.TestCase):
    def test_settings_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            self.assertEqual(load_settings(path), {})
            save_settings({"orchestrator_path": "C:/o.py"}, path)
            self.assertEqual(load_settings(path), {"orchestrator_path": "C:/o.py"})
            path.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_settings(path), {})

    def test_doctor_command(self):
        self.assertEqual(doctor_command("o.py", "R", python="py"), ["py", "o.py", "doctor", "--repo", "R"])

    def test_nonexistent_orchestrator(self):
        code, text = run_doctor("C:/does/not/exist/orquestrador.py", "R")
        self.assertIsNone(code)
        self.assertIn("not found at", text)

    @patch("pipeline_mcp.core.diagnostics.subprocess.run")
    def test_run_doctor(self, run):
        run.return_value = _cp(0, "everything ok", "")
        with tempfile.TemporaryDirectory() as tmp:
            orchestrator = Path(tmp) / "orquestrador.py"
            orchestrator.write_text("", encoding="utf-8")
            self.assertEqual(run_doctor(str(orchestrator), tmp), (0, "everything ok"))
        args, kwargs = run.call_args
        self.assertEqual(args[0][0], sys.executable)
        self.assertEqual(args[0][2:], ["doctor", "--repo", tmp])
        self.assertFalse(kwargs.get("shell", False))


if __name__ == "__main__":
    unittest.main()
