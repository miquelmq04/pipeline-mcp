import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.core.diagnostics import (
    cargar_ajustes,
    ejecutar_doctor,
    guardar_ajustes,
    orden_doctor,
)
from pipeline_mcp.core.environment import (
    anadir_env_a_gitignore,
    aviso_anthropic,
    env_ignorado,
    estado_variables,
    guardar_claves_env,
    instrucciones_env,
    leer_nombres_env,
)


def _cp(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class EnvIgnoradoTests(unittest.TestCase):
    @patch("pipeline_mcp.core.environment.subprocess.run")
    def test_codigos(self, run):
        for codigo, esperado in ((0, True), (1, False), (128, None)):
            run.return_value = _cp(codigo)
            self.assertIs(env_ignorado("R"), esperado)
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["git", "-C", "R", "check-ignore", "-q", ".env"])
        self.assertFalse(kwargs.get("shell", False))

    @patch("pipeline_mcp.core.environment.subprocess.run", side_effect=FileNotFoundError())
    def test_sin_git(self, run):
        self.assertIsNone(env_ignorado("R"))


class GitignoreTests(unittest.TestCase):
    def test_crea_gitignore(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(anadir_env_a_gitignore(tmp))
            self.assertEqual((Path(tmp) / ".gitignore").read_text(encoding="utf-8"), ".env\n")

    def test_anade_sin_salto_final(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / ".gitignore"
            ruta.write_text("node_modules", encoding="utf-8")
            self.assertTrue(anadir_env_a_gitignore(tmp))
            self.assertEqual(ruta.read_text(encoding="utf-8"), "node_modules\n.env\n")

    def test_ya_presente(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / ".gitignore"
            ruta.write_text("a\n.env\n", encoding="utf-8")
            self.assertFalse(anadir_env_a_gitignore(tmp))
            self.assertEqual(ruta.read_text(encoding="utf-8"), "a\n.env\n")


class VariablesTests(unittest.TestCase):
    def test_leer_nombres_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("# c\nA=1\nexport B='2'\nC=\n", encoding="utf-8")
            self.assertEqual(leer_nombres_env(tmp), {"A", "B"})

    def test_estado_variables_sin_valores(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("B=otro_secreto\n", encoding="utf-8")
            res = estado_variables(["A", "B", "Z"], tmp, entorno={"A": "secreto"})
            self.assertEqual([(v.nombre, v.en_entorno, v.en_env) for v in res],
                             [("A", True, False), ("B", False, True), ("Z", False, False)])
            self.assertEqual([v.definida for v in res], [True, True, False])
            self.assertNotIn("secreto", repr(res))

    def test_aviso_anthropic(self):
        self.assertTrue(aviso_anthropic(True, {"ANTHROPIC_API_KEY": "x"}))
        self.assertEqual(aviso_anthropic(False, {"ANTHROPIC_API_KEY": "x"}), "")
        self.assertEqual(aviso_anthropic(True, {}), "")

    def test_instrucciones(self):
        texto = instrucciones_env(["DEEPSEEK_API_KEY"])
        self.assertIn("DEEPSEEK_API_KEY=", texto)
        self.assertNotIn("ANTHROPIC_API_KEY", texto)
        self.assertIn("No hace falta", instrucciones_env([]))


class GuardarClavesEnvTests(unittest.TestCase):
    def test_crea_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pipeline_mcp.core.environment.env_ignorado", return_value=True):
                self.assertEqual(guardar_claves_env(tmp, {"A": "  v1  ", "B": ""}), ["A"])
            self.assertEqual((Path(tmp) / ".env").read_text(encoding="utf-8"), "A=v1\n")

    def test_sustituye_y_conserva_comentarios(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text(
                "# comentario\nexport A=viejo\nOTRA=x\n\n# fin\n", encoding="utf-8"
            )
            with patch("pipeline_mcp.core.environment.env_ignorado", return_value=True):
                self.assertEqual(
                    guardar_claves_env(tmp, {"A": "nuevo", "B": "b"}), ["A", "B"]
                )
            self.assertEqual(
                (Path(tmp) / ".env").read_text(encoding="utf-8"),
                "# comentario\nA=nuevo\nOTRA=x\n\n# fin\nB=b\n",
            )

    def test_no_ignorado(self):
        for valor in (False, None):
            with tempfile.TemporaryDirectory() as tmp:
                with patch("pipeline_mcp.core.environment.env_ignorado", return_value=valor):
                    with self.assertRaises(ValueError) as ctx:
                        guardar_claves_env(tmp, {"A": "secreto"})
                self.assertFalse((Path(tmp) / ".env").exists())
                self.assertNotIn("secreto", str(ctx.exception))
                with patch("pipeline_mcp.core.environment.env_ignorado", return_value=valor):
                    (Path(tmp) / ".env").write_text("X=1\n", encoding="utf-8")
                    with self.assertRaises(ValueError):
                        guardar_claves_env(tmp, {"A": "secreto"})
                self.assertEqual((Path(tmp) / ".env").read_text(encoding="utf-8"), "X=1\n")

    def test_salto_de_linea(self):
        for valor in ("sec\nreto", "sec\rreto"):
            with tempfile.TemporaryDirectory() as tmp:
                with patch("pipeline_mcp.core.environment.env_ignorado", return_value=True):
                    with self.assertRaises(ValueError) as ctx:
                        guardar_claves_env(tmp, {"A": valor})
                self.assertFalse((Path(tmp) / ".env").exists())
                self.assertNotIn("sec", str(ctx.exception))
                self.assertNotIn("reto", str(ctx.exception))
                with patch("pipeline_mcp.core.environment.env_ignorado", return_value=True):
                    (Path(tmp) / ".env").write_text("X=1\n", encoding="utf-8")
                    with self.assertRaises(ValueError):
                        guardar_claves_env(tmp, {"A": valor})
                self.assertEqual((Path(tmp) / ".env").read_text(encoding="utf-8"), "X=1\n")

    def test_nombre_invalido(self):
        for nombre in ("1A", "A B"):
            with tempfile.TemporaryDirectory() as tmp:
                with patch("pipeline_mcp.core.environment.env_ignorado", return_value=True):
                    with self.assertRaises(ValueError):
                        guardar_claves_env(tmp, {nombre: "x"})
                self.assertFalse((Path(tmp) / ".env").exists())

    def test_todo_vacio(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pipeline_mcp.core.environment.env_ignorado", return_value=False):
                self.assertEqual(guardar_claves_env(tmp, {"A": "", "B": "   "}), [])
            self.assertFalse((Path(tmp) / ".env").exists())


class DiagnosticoTests(unittest.TestCase):
    def test_ajustes_ida_y_vuelta(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "ajustes.json"
            self.assertEqual(cargar_ajustes(ruta), {})
            guardar_ajustes({"ruta_orquestador": "C:/o.py"}, ruta)
            self.assertEqual(cargar_ajustes(ruta), {"ruta_orquestador": "C:/o.py"})
            ruta.write_text("{roto", encoding="utf-8")
            self.assertEqual(cargar_ajustes(ruta), {})

    def test_orden_doctor(self):
        self.assertEqual(orden_doctor("o.py", "R", python="py"), ["py", "o.py", "doctor", "--repo", "R"])

    def test_orquestador_inexistente(self):
        codigo, texto = ejecutar_doctor("C:/no/existe/orquestrador.py", "R")
        self.assertIsNone(codigo)
        self.assertIn("No se encuentra", texto)

    @patch("pipeline_mcp.core.diagnostics.subprocess.run")
    def test_ejecuta_doctor(self, run):
        run.return_value = _cp(0, "todo ok", "")
        with tempfile.TemporaryDirectory() as tmp:
            orq = Path(tmp) / "orquestrador.py"
            orq.write_text("", encoding="utf-8")
            self.assertEqual(ejecutar_doctor(str(orq), tmp), (0, "todo ok"))
        args, kwargs = run.call_args
        self.assertEqual(args[0][0], sys.executable)
        self.assertEqual(args[0][2:], ["doctor", "--repo", tmp])
        self.assertFalse(kwargs.get("shell", False))


if __name__ == "__main__":
    unittest.main()
