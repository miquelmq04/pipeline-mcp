import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pipeline_mcp.core.state import WizardState
from pipeline_mcp.core.requirements import (
    Check,
    all_ok,
    check_first_commit,
    check_folder,
    check_git,
    check_git_repo,
    check_python,
    check_requirements,
    create_initial_commit,
    get_repo_root,
)


class TestRequirements(unittest.TestCase):
    def test_current_python_ok(self):
        result = check_python((3, 13, 1))
        self.assertTrue(result.ok)
        self.assertIn("3.13.1", result.detail)

    def test_old_python(self):
        result = check_python((3, 8, 0))
        self.assertFalse(result.ok)

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_git_ok(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="git version 2.45.0\n",
            stderr="",
        )
        result = check_git()
        self.assertTrue(result.ok)
        self.assertEqual(result.detail, "git version 2.45.0")
        args, kwargs = mock_run.call_args
        self.assertEqual(args[0], ["git", "--version"])
        self.assertFalse(kwargs.get("shell", False))

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_git_not_installed(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        result = check_git()
        self.assertFalse(result.ok)

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_git_timeout(self, mock_run):
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="git", timeout=10)
        result = check_git()
        self.assertFalse(result.ok)

    def test_empty_folder(self):
        self.assertFalse(check_folder("").ok)
        self.assertFalse(check_folder("   ").ok)

    def test_missing_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "does_not_exist")
            self.assertFalse(check_folder(path).ok)

    def test_existing_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(check_folder(tmp).ok)

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_git_repo_yes(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="true\n",
            stderr="",
        )
        with tempfile.TemporaryDirectory() as tmp:
            result = check_git_repo(tmp)
            self.assertTrue(result.ok)
            args, _kwargs = mock_run.call_args
            self.assertEqual(
                args[0],
                ["git", "-C", tmp, "rev-parse", "--is-inside-work-tree"],
            )

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_git_repo_no(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr="",
        )
        with tempfile.TemporaryDirectory() as tmp:
            result = check_git_repo(tmp)
            self.assertFalse(result.ok)

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_requirements_without_folder_does_not_call_rev_parse(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="git version 2.45.0\n",
            stderr="",
        )
        results = check_requirements("")
        self.assertEqual(len(results), 4)
        self.assertEqual(
            [c.name for c in results],
            ["Python", "Git", "Folder", "Git repository"],
        )
        self.assertFalse(results[-1].ok)
        self.assertEqual(mock_run.call_count, 1)

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_requirements_all_ok(self, mock_run):
        mock_run.side_effect = [
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="git version 2.45.0\n",
                stderr="",
            ),
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="true\n",
                stderr="",
            ),
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="abc123\n",
                stderr="",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            results = check_requirements(tmp)
            self.assertTrue(all_ok(results))
            self.assertEqual(len(results), 5)
            self.assertEqual(results[-1].name, "First commit")

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_requirements_bad_repo_does_not_check_commit(self, mock_run):
        mock_run.side_effect = [
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="git version 2.45.0\n",
                stderr="",
            ),
            subprocess.CompletedProcess(
                args=[],
                returncode=128,
                stdout="",
                stderr="",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            results = check_requirements(tmp)
            self.assertEqual(len(results), 4)
            self.assertEqual(results[-1].name, "Git repository")
            self.assertEqual(mock_run.call_count, 2)

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_requirements_without_commit_five(self, mock_run):
        mock_run.side_effect = [
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="git version 2.45.0\n",
                stderr="",
            ),
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="true\n",
                stderr="",
            ),
            subprocess.CompletedProcess(
                args=[],
                returncode=1,
                stdout="",
                stderr="",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            results = check_requirements(tmp)
            self.assertEqual(len(results), 5)
            self.assertEqual(results[-1].name, "First commit")
            self.assertFalse(results[-1].ok)
            self.assertIn("Create the initial commit", results[-1].detail)
            self.assertFalse(all_ok(results))

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_first_commit_arguments(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="abc123\n",
            stderr="",
        )
        result = check_first_commit("C:/r")
        self.assertTrue(result.ok)
        args, kwargs = mock_run.call_args
        self.assertEqual(
            args[0],
            ["git", "-C", "C:/r", "rev-parse", "--verify", "--quiet", "HEAD"],
        )
        self.assertIsNot(kwargs.get("shell"), True)

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_create_initial_commit_git_error(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr="Please tell me who you are\n",
        )
        ok, message = create_initial_commit("C:/r")
        self.assertFalse(ok)
        self.assertEqual(message, "Please tell me who you are")
        args, _kwargs = mock_run.call_args
        self.assertEqual(
            args[0],
            ["git", "-C", "C:/r", "commit", "--allow-empty", "-m", "Initial commit"],
        )

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_create_initial_commit_without_git(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        result = create_initial_commit("C:/r")
        self.assertFalse(result[0])

    def test_all_ok_empty_list(self):
        self.assertFalse(all_ok([]))

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_get_repo_root_ok(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="C:/repo/root\n",
            stderr="",
        )
        result = get_repo_root("C:/repo/root/sub")
        self.assertEqual(result, os.path.normpath("C:/repo/root"))
        args, kwargs = mock_run.call_args
        self.assertEqual(
            args[0],
            ["git", "-C", "C:/repo/root/sub", "rev-parse", "--show-toplevel"],
        )
        self.assertIsNot(kwargs.get("shell"), True)

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_get_repo_root_failure(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr="",
        )
        self.assertEqual(get_repo_root("C:/repo/root/sub"), "")

    @patch("pipeline_mcp.core.requirements.subprocess.run")
    def test_get_repo_root_without_git(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        self.assertEqual(get_repo_root("C:/repo/root/sub"), "")


@unittest.skipUnless(shutil.which("git"), "git not available")
class TestRealFirstCommit(unittest.TestCase):
    def _repo(self, tmp):
        subprocess.run(["git", "init", tmp], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", tmp, "config", "user.name", "Test"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "-C", tmp, "config", "user.email", "test@example.com"],
            check=True,
            capture_output=True,
        )
        return tmp

    def test_new_repo_without_commit(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            self._repo(tmp)
            self.assertFalse(check_first_commit(tmp).ok)
            results = check_requirements(tmp)
            self.assertEqual(len(results), 5)
            self.assertFalse(results[-1].ok)

    def test_create_initial_commit_real(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            self._repo(tmp)
            with open(os.path.join(tmp, "a.txt"), "w", encoding="utf-8") as file:
                file.write("hello\n")
            ok, _message = create_initial_commit(tmp)
            self.assertTrue(ok)
            self.assertTrue(check_first_commit(tmp).ok)
            output = subprocess.run(
                ["git", "-C", tmp, "ls-files"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(output.stdout.strip(), "")
            self.assertTrue(all_ok(check_requirements(tmp)))


class TestExtendedState(unittest.TestCase):
    def test_default_values(self):
        state = WizardState()
        self.assertEqual(state.planner, {"provider": "claude_cli", "model": "opus"})
        self.assertEqual(
            state.executor,
            {
                "provider": "openai_compat",
                "model": "deepseek-v4-flash",
                "base_url": "https://api.deepseek.com",
                "key_env": "DEEPSEEK_API_KEY",
            },
        )
        self.assertEqual(
            state.prices,
            {
                "claude-opus-5-5": [4.0, 20.0],
                "claude-sonnet-5-5": [2.0, 10.0],
                "deepseek-v4-flash": [0.3, 1.2],
            },
        )
        self.assertEqual(state.budget_usd, 3.0)

    def test_prices_not_shared(self):
        state_a = WizardState()
        state_b = WizardState()
        state_a.prices["claude-opus-5-5"][0] = 999.0
        state_a.prices["new"] = [1.0, 2.0]
        self.assertNotIn("new", state_b.prices)
        self.assertEqual(state_b.prices["claude-opus-5-5"], [4.0, 20.0])

    def test_root_uses_repo_path_if_no_repo_root(self):
        state = WizardState(repo_path="C:/repo/sub")
        self.assertEqual(state.root(), "C:/repo/sub")

    def test_root_uses_repo_root_if_present(self):
        state = WizardState(repo_path="C:/repo/sub", repo_root="C:/repo")
        self.assertEqual(state.root(), "C:/repo")


if __name__ == "__main__":
    unittest.main()
