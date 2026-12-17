import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pipeline_mcp.logica.estado import EstadoAsistente
from pipeline_mcp.logica.requisitos import (
    Comprobacion,
    comprobar_carpeta,
    comprobar_git,
    comprobar_primer_commit,
    comprobar_python,
    comprobar_repo_git,
    comprobar_requisitos,
    crear_commit_inicial,
    obtener_raiz_repo,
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

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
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

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_git_no_instalado(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        resultado = comprobar_git()
        self.assertFalse(resultado.ok)

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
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

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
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

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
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

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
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

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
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
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="abc123\n",
                stderr="",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            resultados = comprobar_requisitos(tmp)
            self.assertTrue(todo_correcto(resultados))
            self.assertEqual(len(resultados), 5)
            self.assertEqual(resultados[-1].nombre, "Primer commit")

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_requisitos_repo_mal_no_comprueba_commit(self, mock_run):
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
            resultados = comprobar_requisitos(tmp)
            self.assertEqual(len(resultados), 4)
            self.assertEqual(resultados[-1].nombre, "Repositorio git")
            self.assertEqual(mock_run.call_count, 2)

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_requisitos_sin_commit_cinco(self, mock_run):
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
            resultados = comprobar_requisitos(tmp)
            self.assertEqual(len(resultados), 5)
            self.assertEqual(resultados[-1].nombre, "Primer commit")
            self.assertFalse(resultados[-1].ok)
            self.assertIn("Crear commit inicial", resultados[-1].detalle)
            self.assertFalse(todo_correcto(resultados))

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_primer_commit_argumentos(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="abc123\n",
            stderr="",
        )
        resultado = comprobar_primer_commit("C:/r")
        self.assertTrue(resultado.ok)
        args, kwargs = mock_run.call_args
        self.assertEqual(
            args[0],
            ["git", "-C", "C:/r", "rev-parse", "--verify", "--quiet", "HEAD"],
        )
        self.assertIsNot(kwargs.get("shell"), True)

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_crear_commit_inicial_error_git(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr="Please tell me who you are\n",
        )
        ok, mensaje = crear_commit_inicial("C:/r")
        self.assertFalse(ok)
        self.assertEqual(mensaje, "Please tell me who you are")
        args, _kwargs = mock_run.call_args
        self.assertEqual(
            args[0],
            ["git", "-C", "C:/r", "commit", "--allow-empty", "-m", "Commit inicial"],
        )

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_crear_commit_inicial_sin_git(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        resultado = crear_commit_inicial("C:/r")
        self.assertFalse(resultado[0])

    def test_todo_correcto_lista_vacia(self):
        self.assertFalse(todo_correcto([]))

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_obtener_raiz_repo_ok(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="C:/repo/raiz\n",
            stderr="",
        )
        resultado = obtener_raiz_repo("C:/repo/raiz/sub")
        self.assertEqual(resultado, os.path.normpath("C:/repo/raiz"))
        args, kwargs = mock_run.call_args
        self.assertEqual(
            args[0],
            ["git", "-C", "C:/repo/raiz/sub", "rev-parse", "--show-toplevel"],
        )
        self.assertIsNot(kwargs.get("shell"), True)

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_obtener_raiz_repo_fallo(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr="",
        )
        self.assertEqual(obtener_raiz_repo("C:/repo/raiz/sub"), "")

    @patch("pipeline_mcp.logica.requisitos.subprocess.run")
    def test_obtener_raiz_repo_sin_git(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        self.assertEqual(obtener_raiz_repo("C:/repo/raiz/sub"), "")


@unittest.skipUnless(shutil.which("git"), "git no disponible")
class TestPrimerCommitReal(unittest.TestCase):
    def _repo(self, tmp):
        subprocess.run(["git", "init", tmp], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", tmp, "config", "user.name", "Prueba"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "-C", tmp, "config", "user.email", "prueba@example.com"],
            check=True,
            capture_output=True,
        )
        return tmp

    def test_repo_nuevo_sin_commit(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            self._repo(tmp)
            self.assertFalse(comprobar_primer_commit(tmp).ok)
            resultados = comprobar_requisitos(tmp)
            self.assertEqual(len(resultados), 5)
            self.assertFalse(resultados[-1].ok)

    def test_crear_commit_inicial_real(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            self._repo(tmp)
            with open(os.path.join(tmp, "a.txt"), "w", encoding="utf-8") as archivo:
                archivo.write("hola\n")
            ok, _mensaje = crear_commit_inicial(tmp)
            self.assertTrue(ok)
            self.assertTrue(comprobar_primer_commit(tmp).ok)
            salida = subprocess.run(
                ["git", "-C", tmp, "ls-files"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(salida.stdout.strip(), "")
            self.assertTrue(todo_correcto(comprobar_requisitos(tmp)))


class TestEstadoAmpliado(unittest.TestCase):
    def test_valores_por_defecto(self):
        estado = EstadoAsistente()
        self.assertEqual(estado.planner, {"provider": "claude_cli", "model": "opus"})
        self.assertEqual(
            estado.executor,
            {
                "provider": "openai_compat",
                "model": "deepseek-v4-flash",
                "base_url": "https://api.deepseek.com",
                "key_env": "DEEPSEEK_API_KEY",
            },
        )
        self.assertEqual(
            estado.precios,
            {
                "claude-opus-5-5": [4.0, 20.0],
                "claude-sonnet-5-5": [2.0, 10.0],
                "deepseek-v4-flash": [0.3, 1.2],
            },
        )
        self.assertEqual(estado.budget_usd, 3.0)

    def test_precios_no_compartidos(self):
        estado_a = EstadoAsistente()
        estado_b = EstadoAsistente()
        estado_a.precios["claude-opus-5-5"][0] = 999.0
        estado_a.precios["nuevo"] = [1.0, 2.0]
        self.assertNotIn("nuevo", estado_b.precios)
        self.assertEqual(estado_b.precios["claude-opus-5-5"], [4.0, 20.0])

    def test_raiz_usa_ruta_repo_si_no_hay_raiz_repo(self):
        estado = EstadoAsistente(ruta_repo="C:/repo/sub")
        self.assertEqual(estado.raiz(), "C:/repo/sub")

    def test_raiz_usa_raiz_repo_si_existe(self):
        estado = EstadoAsistente(ruta_repo="C:/repo/sub", raiz_repo="C:/repo")
        self.assertEqual(estado.raiz(), "C:/repo")


if __name__ == "__main__":
    unittest.main()
