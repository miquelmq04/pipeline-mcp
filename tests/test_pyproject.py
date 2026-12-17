import fnmatch
import importlib
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


@unittest.skipUnless(sys.version_info >= (3, 11), "tomllib requiere Python 3.11")
class TestPyproject(unittest.TestCase):
    def setUp(self):
        import tomllib

        with open(RAIZ / "pyproject.toml", "rb") as f:
            self.datos = tomllib.load(f)

    def test_nombre(self):
        self.assertEqual(self.datos["project"]["name"], "pipeline-mcp")

    def test_version_coincide(self):
        import pipeline_mcp

        self.assertEqual(self.datos["project"]["version"], pipeline_mcp.__version__)

    def test_sin_dependencias(self):
        self.assertEqual(self.datos["project"]["dependencies"], [])
        self.assertNotIn("license", self.datos["project"])

    def test_script_apunta_a_callable(self):
        destino = self.datos["project"]["scripts"]["pipeline-mcp"]
        modulo, funcion = destino.split(":")
        obj = getattr(importlib.import_module(modulo), funcion)
        self.assertTrue(callable(obj))

    def test_tests_no_incluido(self):
        patrones = self.datos["tool"]["setuptools"]["packages"]["find"]["include"]
        for objetivo in ("tests", "tests.test_main"):
            for patron in patrones:
                self.assertFalse(fnmatch.fnmatch(objetivo, patron))
        for objetivo in ("pipeline_mcp", "pipeline_mcp.mcp"):
            self.assertTrue(
                any(fnmatch.fnmatch(objetivo, patron) for patron in patrones)
            )


class TestGitignore(unittest.TestCase):
    def test_lineas(self):
        lineas = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
        for esperada in ("build/", "dist/", "*.egg-info/", ".env", "__pycache__/"):
            self.assertIn(esperada, lineas)
