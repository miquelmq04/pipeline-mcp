import json
import tempfile
import unittest
from pathlib import Path

from pipeline_mcp.core.config import (
    build_pipeline,
    claude_md_exists,
    claude_md_template,
    default_prices,
    detect_test_command,
    pipeline_exists,
    pipeline_to_text,
    read_number,
    write_files,
)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _pipeline_repo() -> dict:
    path = Path(__file__).resolve().parent.parent / "pipeline.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class DetectTestCommandTests(unittest.TestCase):
    def test_package_json_with_test_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(Path(tmp) / "package.json", json.dumps({"scripts": {"test": "jest"}}))
            self.assertEqual(detect_test_command(root=tmp), "npm test")

    def test_package_json_without_scripts_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(Path(tmp) / "package.json", json.dumps({"name": "demo"}))
            _write(Path(tmp) / "go.mod", "module demo\n")
            self.assertEqual(detect_test_command(root=tmp), "go test ./...")

    def test_pytest_ini(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(Path(tmp) / "pytest.ini", "[pytest]\n")
            self.assertEqual(detect_test_command(root=tmp), "pytest")

    def test_pyproject_with_pytest(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(
                Path(tmp) / "pyproject.toml",
                "[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n",
            )
            self.assertEqual(detect_test_command(root=tmp), "pytest")

    def test_go_mod(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(Path(tmp) / "go.mod", "module demo\n")
            self.assertEqual(detect_test_command(root=tmp), "go test ./...")

    def test_tests_folder_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tests").mkdir()
            self.assertEqual(detect_test_command(root=tmp, platform="win32"), "py -m unittest -q")

    def test_tests_folder_linux(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tests").mkdir()
            self.assertEqual(detect_test_command(root=tmp, platform="linux"), "python -m unittest -q")

    def test_test_py_at_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(Path(tmp) / "test_something.py", "import unittest\n")
            self.assertEqual(detect_test_command(root=tmp, platform="linux"), "python -m unittest -q")

    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(detect_test_command(root=tmp), "")


class ReadNumberTests(unittest.TestCase):
    def test_decimal_comma(self):
        self.assertEqual(read_number("3,5"), 3.5)

    def test_invalid_text(self):
        self.assertIsNone(read_number("abc"))

    def test_negative(self):
        self.assertIsNone(read_number("-1"))

    def test_zero_with_exclusive_minimum(self):
        self.assertIsNone(read_number("0", exclusive_minimum=True))


class BuildPipelineTests(unittest.TestCase):
    def test_default_keys_and_values(self):
        repo = _pipeline_repo()
        data = build_pipeline(
            test_command="py -m unittest -q",
            planner=dict(repo["planner"]),
            executor=dict(repo["executor"]),
            prices=default_prices(),
            budget_usd=3,
        )
        self.assertEqual(
            list(data.keys()),
            [
                "test_command",
                "context_files",
                "planner",
                "executor",
                "prices_per_million",
                "max_issues",
                "max_attempts",
                "budget_usd",
            ],
        )
        expected = json.loads(json.dumps(repo))
        expected.pop("_nota", None)
        # Limits tuned for this repository only; build_pipeline does not set them.
        expected.pop("max_edit_files", None)
        expected.pop("max_files_read", None)
        if isinstance(expected.get("prices_per_million"), dict):
            expected["prices_per_million"].pop("_nota", None)
        self.assertEqual(data, expected)

    def test_ignores_extra_keys(self):
        repo = _pipeline_repo()
        executor = dict(repo["executor"])
        executor["api_key"] = "x"
        data = build_pipeline(
            test_command="py -m unittest -q",
            planner=dict(repo["planner"]),
            executor=executor,
            prices=default_prices(),
            budget_usd=3,
        )
        self.assertNotIn("api_key", data["executor"])

    def test_deepseek_gets_max_tokens(self):
        executor = {
            "provider": "openai_compat",
            "model": "deepseek-v4-flash",
            "base_url": "https://api.deepseek.com",
            "key_env": "DEEPSEEK_API_KEY",
        }
        data = build_pipeline(
            test_command="",
            planner={"provider": "claude_cli", "model": "opus"},
            executor=executor,
            prices={},
            budget_usd=3,
        )
        self.assertEqual(data["executor"]["max_tokens"], 32000)
        self.assertNotIn("max_tokens", data["planner"])

    def test_other_provider_without_max_tokens(self):
        executor = {
            "provider": "openai_compat",
            "model": "x/y",
            "base_url": "https://openrouter.ai/api/v1",
            "key_env": "OPENROUTER_API_KEY",
        }
        data = build_pipeline(
            test_command="",
            planner={"provider": "claude_cli", "model": "opus"},
            executor=executor,
            prices={},
            budget_usd=3,
        )
        self.assertNotIn("max_tokens", data["executor"])

    def test_pipeline_to_text(self):
        text = pipeline_to_text({"a": 1, "b": "ñ"})
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(json.loads(text), {"a": 1, "b": "ñ"})

    def test_claude_md_template(self):
        text = claude_md_template(project_name="Demo", test_command="py -m unittest -q")
        self.assertTrue(text.startswith("# Demo\n"))
        for section in ("## What it does", "## Structure", "## Conventions", "## Tests"):
            self.assertIn(section, text)
        self.assertIn("py -m unittest -q", text)


class WriteFilesTests(unittest.TestCase):
    def test_existing_pipeline_raises_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(Path(tmp) / "pipeline.json", "{}\n")
            with self.assertRaises(FileExistsError):
                write_files(root=tmp, pipeline_text="new\n")

    def test_overwrites_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pipeline.json"
            _write(path, "{}\n")
            written = write_files(root=tmp, pipeline_text="new\n", overwrite=True)
            self.assertEqual(path.read_text(encoding="utf-8"), "new\n")
            self.assertIn(str(path), written)

    def test_never_overwrites_claude_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            claude_path = Path(tmp) / "CLAUDE.md"
            _write(claude_path, "original\n")
            written = write_files(
                root=tmp, pipeline_text="pipe\n", claude_md_text="new template\n"
            )
            self.assertEqual(claude_path.read_text(encoding="utf-8"), "original\n")
            self.assertNotIn(str(claude_path), written)

    def test_pipeline_and_claude_md_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(pipeline_exists(root=tmp))
            self.assertFalse(claude_md_exists(root=tmp))
            _write(Path(tmp) / "pipeline.json", "{}\n")
            _write(Path(tmp) / "CLAUDE.md", "# Demo\n")
            self.assertTrue(pipeline_exists(root=tmp))
            self.assertTrue(claude_md_exists(root=tmp))


if __name__ == "__main__":
    unittest.main()
