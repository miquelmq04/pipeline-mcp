import contextlib
import importlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pipeline_mcp.mcp import dialogo_clave


def _repo_git():
    tmp = tempfile.TemporaryDirectory()
    subprocess.run(["git", "init", "-q"], cwd=tmp.name, check=True)
    return tmp


class TestDialogoClave(unittest.TestCase):
    def _repo_git_limpio(self):
        tmp = _repo_git()
        self.addCleanup(tmp.cleanup)
        return tmp.name

    def _temporal(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return tmp.name

    def _ejecutar(self, repo, variable):
        salida = io.StringIO()
        errores = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
            codigo = dialogo_clave.main(["--repo", repo, "--variable", variable])
        return codigo, salida.getvalue(), errores.getvalue()

    def test_guarda_clave_en_env(self):
        repo = self._repo_git_limpio()

        with patch(
            "pipeline_mcp.mcp.dialogo_clave.pedir_valor", return_value="secreto123"
        ):
            codigo, salida, errores = self._ejecutar(repo, "DEEPSEEK_API_KEY")

        self.assertEqual(codigo, 0)

        env = os.path.join(repo, ".env")
        self.assertTrue(os.path.exists(env))
        with open(env, encoding="utf-8") as f:
            self.assertIn("DEEPSEEK_API_KEY=secreto123", f.read())

        gitignore = os.path.join(repo, ".gitignore")
        self.assertTrue(os.path.exists(gitignore))
        with open(gitignore, encoding="utf-8") as f:
            lineas = [line.strip() for line in f.read().splitlines()]
        self.assertIn(".env", lineas)

        self.assertEqual(salida, "")
        self.assertNotIn("secreto123", errores)

    def test_cancelada_no_guarda_env(self):
        repo = self._repo_git_limpio()

        with patch("pipeline_mcp.mcp.dialogo_clave.pedir_valor", return_value=None):
            codigo, _salida, _errores = self._ejecutar(repo, "DEEPSEEK_API_KEY")

        self.assertEqual(codigo, 1)
        self.assertFalse(os.path.exists(os.path.join(repo, ".env")))

    def test_error_si_no_es_repo_git(self):
        repo = self._temporal()

        with patch(
            "pipeline_mcp.mcp.dialogo_clave.pedir_valor", return_value="secreto123"
        ):
            codigo, salida, errores = self._ejecutar(repo, "DEEPSEEK_API_KEY")

        self.assertEqual(codigo, 2)
        self.assertNotIn("secreto123", errores)
        self.assertNotIn("secreto123", salida)
        self.assertFalse(os.path.exists(os.path.join(repo, ".env")))

    def test_rechaza_nombres_no_validos_o_anthropic(self):
        repo = self._temporal()

        for variable in ("ANTHROPIC_API_KEY", "1MAL"):
            with self.subTest(variable=variable):
                with patch(
                    "pipeline_mcp.mcp.dialogo_clave.pedir_valor",
                    return_value="secreto123",
                ) as mock_pedir:
                    codigo, salida, errores = self._ejecutar(repo, variable)

                self.assertEqual(codigo, 2)
                mock_pedir.assert_not_called()
                self.assertEqual(salida, "")
                self.assertNotIn("secreto123", errores)

    def test_error_al_abrir_la_ventana(self):
        repo = self._repo_git_limpio()

        with patch(
            "pipeline_mcp.mcp.dialogo_clave.pedir_valor",
            side_effect=RuntimeError("sin pantalla"),
        ):
            codigo, salida, errores = self._ejecutar(repo, "DEEPSEEK_API_KEY")

        self.assertEqual(codigo, 2)
        self.assertEqual(salida, "")
        self.assertIn("No se ha podido abrir la ventana: RuntimeError", errores)

    def test_importar_no_carga_tkinter(self):
        if "tkinter" in sys.modules:
            self.skipTest("tkinter ya estaba cargado")

        importlib.import_module("pipeline_mcp.mcp.dialogo_clave")
        self.assertNotIn("tkinter", sys.modules)


if __name__ == "__main__":
    unittest.main()
