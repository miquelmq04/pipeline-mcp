import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from wizard.logica.requisitos import (
    Comprobacion,
    comprobar_carpeta,
    comprobar_git,
    comprobar_python,
    comprobar_repo_git,
    comprobar_requisitos,
    todo_correcto,
)


class TestRequisitos(unittest.TestCase):
    def test_python_actual_ok(self):
        resultado = comprobar_python((3, 13, 1))
        self.assertTrue(resultado.ok)
        self.assertIn("3.13.1", resultado.detalle)

    def test_python_antiguo(self):
        resultado = comprobar_python((3, 8, 0))
        self.assertFalse(resultado.ok)

    @patch("wizard.logica.requisitos.subprocess.run")
    def test_git_ok(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="git version 2.45.0\n",
            stderr="",
        )
        resultado = comprobar_git()
        self.assertTrue(resultado.ok)
        self.assertEqual(resultado.detalle, "git version 2.45.0")
        args, kwargs = mock_run.call_args
        self.assertEqual(args[0], ["git", "--version"])
        self.assertFalse(kwargs.get("shell", False))

    @patch("wizard.logica.requisitos.subprocess.run")
    def test_git_no_instalado(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        resultado = comprobar_git()
        self.assertFalse(resultado.ok)

    @patch("wizard.logica.requisitos.subprocess.run")
    def test_git_timeout(self, mock_run):
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="git", timeout=10)
        resultado = comprobar_git()
        self.assertFalse(resultado.ok)

    def test_carpeta_vacia(self):
        self.assertFalse(comprobar_carpeta("").ok)
        self.assertFalse(comprobar_carpeta("   ").ok)

    def test_carpeta_inexistente(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, "no_existe")
            self.assertFalse(comprobar_carpeta(ruta).ok)

    def test_carpeta_existente(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(comprobar_carpeta(tmp).ok)

    @patch("wizard.logica.requisitos.subprocess.run")
    def test_repo_git_si(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="true\n",
            stderr="",
        )
        with tempfile.TemporaryDirectory() as tmp:
            resultado = comprobar_repo_git(tmp)
            self.assertTrue(resultado.ok)
            args, _kwargs = mock_run.call_args
            self.assertEqual(
                args[0],
                ["git", "-C", tmp, "rev-parse", "--is-inside-work-tree"],
            )

    @patch("wizard.logica.requisitos.subprocess.run")
    def test_repo_git_no(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr="",
        )
        with tempfile.TemporaryDirectory() as tmp:
            resultado = comprobar_repo_git(tmp)
            self.assertFalse(resultado.ok)

    @patch("wizard.logica.requisitos.subprocess.run")
    def test_requisitos_sin_carpeta_no_llama_rev_parse(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="git version 2.45.0\n",
            stderr="",
        )
        resultados = comprobar_requisitos("")
        self.assertEqual(len(resultados), 4)
        self.assertEqual(
            [c.nombre for c in resultados],
            ["Python", "Git", "Carpeta", "Repositorio git"],
        )
        self.assertFalse(resultados[-1].ok)
        self.assertEqual(mock_run.call_count, 1)

    @patch("wizard.logica.requisitos.subprocess.run")
    def test_requisitos_todo_ok(self, mock_run):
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
        ]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(todo_correcto(comprobar_requisitos(tmp)))

    def test_todo_correcto_lista_vacia(self):
        self.assertFalse(todo_correcto([]))


if __name__ == "__main__":
    unittest.main()
