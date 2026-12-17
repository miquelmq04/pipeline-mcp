import json
import subprocess
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.mcp.herramientas_repo import (
    HERRAMIENTAS,
    herramienta_comprobar_requisitos,
    herramienta_comprobar_sesion_claude,
    herramienta_crear_commit_inicial,
    herramienta_detectar_tests,
    herramienta_escribir_configuracion,
)
from pipeline_mcp.mcp.protocolo import ErrorHerramienta


@contextmanager
def _repo_git():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
        subprocess.run(
            ["git", "config", "user.email", "prueba@example.com"],
            cwd=str(repo),
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Prueba"], cwd=str(repo), check=True
        )
        subprocess.run(
            ["git", "config", "core.autocrlf", "false"],
            cwd=str(repo),
            check=True,
        )
        yield repo


def _args_config(repo: Path, **extra) -> dict:
    argumentos = {
        "repo": str(repo),
        "planner": {"provider": "claude_cli", "model": "opus"},
        "executor": {
            "provider": "openai_compat",
            "model": "deepseek-v4-flash",
            "base_url": "https://api.deepseek.com",
            "key_env": "DEEPSEEK_API_KEY",
        },
    }
    argumentos.update(extra)
    return argumentos


class TestHerramientasRepo(unittest.TestCase):
    def test_comprobar_requisitos_y_commit_inicial(self):
        with _repo_git() as repo:
            argumentos = {"repo": str(repo)}
            resultado = herramienta_comprobar_requisitos(argumentos)
            self.assertFalse(resultado["todo_correcto"])
            self.assertEqual(resultado["raiz"], "")

            creado = herramienta_crear_commit_inicial(argumentos)
            self.assertTrue(creado["creado"])

            segundo = herramienta_crear_commit_inicial(argumentos)
            self.assertFalse(segundo["creado"])

            resultado = herramienta_comprobar_requisitos(argumentos)
            self.assertTrue(resultado["todo_correcto"])
            self.assertTrue(resultado["raiz"])

    def test_crear_commit_inicial_fuera_de_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ErrorHerramienta):
                herramienta_crear_commit_inicial({"repo": tmp})

    def test_comprobar_sesion_claude(self):
        salida = '{"loggedIn": true, "authMethod": "claude.ai", "email": "persona@example.com", "orgName": "Org"}'
        with patch(
            "pipeline_mcp.mcp.herramientas_repo.shutil.which", return_value="C:/claude.exe"
        ), patch("pipeline_mcp.mcp.herramientas_repo.subprocess.run") as ejecutar:
            ejecutar.return_value = subprocess.CompletedProcess(
                [], 0, stdout=salida, stderr=""
            )
            resultado = herramienta_comprobar_sesion_claude({})
        self.assertEqual(
            resultado,
            {"instalado": True, "sesion_iniciada": True, "metodo": "claude.ai"},
        )
        self.assertNotIn("persona@example.com", json.dumps(resultado))
        args, kwargs = ejecutar.call_args
        self.assertEqual(args[0], ["C:/claude.exe", "auth", "status"])
        self.assertFalse(kwargs.get("shell", False))

    def test_comprobar_sesion_claude_casos_sin_sesion(self):
        with patch("pipeline_mcp.mcp.herramientas_repo.shutil.which", return_value=None):
            self.assertEqual(
                herramienta_comprobar_sesion_claude({}),
                {"instalado": False, "sesion_iniciada": False, "metodo": None},
            )
        with patch(
            "pipeline_mcp.mcp.herramientas_repo.shutil.which", return_value="C:/claude.exe"
        ), patch("pipeline_mcp.mcp.herramientas_repo.subprocess.run") as ejecutar:
            ejecutar.return_value = subprocess.CompletedProcess(
                [], 0, stdout="no es json", stderr=""
            )
            self.assertEqual(
                herramienta_comprobar_sesion_claude({}),
                {"instalado": True, "sesion_iniciada": False, "metodo": None},
            )
        with patch(
            "pipeline_mcp.mcp.herramientas_repo.shutil.which", return_value="C:/claude.exe"
        ), patch("pipeline_mcp.mcp.herramientas_repo.subprocess.run") as ejecutar:
            ejecutar.return_value = subprocess.CompletedProcess(
                [], 0, stdout='{"loggedIn": false, "authMethod": "claude.ai"}', stderr=""
            )
            self.assertEqual(
                herramienta_comprobar_sesion_claude({}),
                {"instalado": True, "sesion_iniciada": False, "metodo": None},
            )

    def test_detectar_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tests").mkdir()
            resultado = herramienta_detectar_tests({"repo": tmp})
            self.assertTrue(resultado["encontrado"])
            self.assertTrue(resultado["test_command"])

    def test_escribir_configuracion(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            resultado = herramienta_escribir_configuracion(
                _args_config(repo, test_command="pytest -q")
            )
            self.assertTrue((repo / "pipeline.json").exists())
            self.assertTrue((repo / "CLAUDE.md").exists())
            self.assertEqual(resultado["variables_necesarias"], ["DEEPSEEK_API_KEY"])
            self.assertTrue(resultado["usa_suscripcion"])

            with self.assertRaises(ErrorHerramienta):
                herramienta_escribir_configuracion(
                    _args_config(repo, test_command="pytest -q")
                )

            resultado = herramienta_escribir_configuracion(
                _args_config(repo, test_command="pytest -q", sobrescribir=True)
            )
            self.assertEqual(resultado["escritos"], ["pipeline.json"])

            executor_anthropic = {
                "provider": "openai_compat",
                "model": "deepseek-v4-flash",
                "base_url": "https://api.deepseek.com",
                "key_env": "ANTHROPIC_API_KEY",
            }
            with self.assertRaises(ErrorHerramienta):
                herramienta_escribir_configuracion(
                    _args_config(repo, executor=executor_anthropic)
                )

    def test_nombres_herramientas(self):
        self.assertEqual(
            [h.nombre for h in HERRAMIENTAS],
            [
                "comprobar_requisitos",
                "crear_commit_inicial",
                "comprobar_sesion_claude",
                "detectar_tests",
                "escribir_configuracion",
            ],
        )


if __name__ == "__main__":
    unittest.main()
