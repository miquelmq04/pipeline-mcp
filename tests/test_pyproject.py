import fnmatch
import importlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@unittest.skipUnless(sys.version_info >= (3, 11), "tomllib requires Python 3.11")
class TestPyproject(unittest.TestCase):
    def setUp(self):
        import tomllib

        with open(ROOT / "pyproject.toml", "rb") as f:
            self.data = tomllib.load(f)

    def test_name(self):
        self.assertEqual(self.data["project"]["name"], "pipeline-mcp")

    def test_version_matches(self):
        import pipeline_mcp

        self.assertEqual(self.data["project"]["version"], pipeline_mcp.__version__)

    def test_no_dependencies(self):
        self.assertEqual(self.data["project"]["dependencies"], [])
        self.assertNotIn("license", self.data["project"])

    def test_script_points_to_callable(self):
        target = self.data["project"]["scripts"]["pipeline-mcp"]
        module, function = target.split(":")
        obj = getattr(importlib.import_module(module), function)
        self.assertTrue(callable(obj))

    def test_tests_not_included(self):
        patterns = self.data["tool"]["setuptools"]["packages"]["find"]["include"]
        for name in ("tests", "tests.test_main"):
            for pattern in patterns:
                self.assertFalse(fnmatch.fnmatch(name, pattern))
        for name in ("pipeline_mcp", "pipeline_mcp.mcp"):
            self.assertTrue(
                any(fnmatch.fnmatch(name, pattern) for pattern in patterns)
            )


class TestGitignore(unittest.TestCase):
    def test_lines(self):
        lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        for expected in ("build/", "dist/", "*.egg-info/", ".env", "__pycache__/"):
            self.assertIn(expected, lines)
