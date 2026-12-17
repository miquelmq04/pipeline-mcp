import contextlib
import importlib
import io
import os
import unittest
from unittest.mock import patch

principal = importlib.import_module("pipeline_mcp.mcp.__main__")


class TestMain(unittest.TestCase):
    def test_version(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                principal.main(["--version"])
        self.assertIn(cm.exception.code, (0, None))
        self.assertEqual(buf.getvalue().strip(), "pipeline-mcp 0.1.0")

    def test_help_en_espanol(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                principal.main(["--help"])
        self.assertIn(cm.exception.code, (0, None))
        salida = buf.getvalue()
        self.assertIn("PIPELINE_ORQUESTRADOR", salida)
        self.assertIn("MCP", salida)

    def test_orquestrador_fija_variable(self):
        with patch.dict(os.environ, {}, clear=False), patch.object(
            principal, "servir"
        ) as servir_falso, patch.object(
            principal.sys, "stdin", io.StringIO()
        ), patch.object(principal.sys, "stdout", io.StringIO()):
            principal.main(["--orquestrador", "/ruta/orq.py"])
            self.assertEqual(
                os.environ["PIPELINE_ORQUESTRADOR"], "/ruta/orq.py"
            )
        servir_falso.assert_called_once()

    def test_sin_argumentos_llama_a_servir(self):
        stdin_falso = io.StringIO()
        stdout_falso = io.StringIO()
        with patch.dict(os.environ, {}, clear=False), patch.object(
            principal, "servir"
        ) as servir_falso, patch.object(
            principal.sys, "stdin", stdin_falso
        ), patch.object(principal.sys, "stdout", stdout_falso):
            principal.main([])
        servir_falso.assert_called_once()
        argumentos = servir_falso.call_args.args
        self.assertIs(argumentos[0], stdin_falso)
        self.assertIs(argumentos[1], stdout_falso)
        self.assertIsInstance(argumentos[2], list)
        self.assertEqual(len(argumentos[2]), 15)


if __name__ == "__main__":
    unittest.main()
