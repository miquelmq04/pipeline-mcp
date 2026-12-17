import json
import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest import mock

from wizard.logica.estado import EstadoAsistente
from wizard.pasos.paso_archivos import PasoArchivos
from wizard.pasos.paso_claves import PasoClaves


class _ConTkYCarpeta(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Sin pantalla disponible")
        self.root.withdraw()
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.estado = EstadoAsistente(raiz_repo=str(self.raiz), test_command="py -m unittest -q")

    def tearDown(self) -> None:
        self.root.destroy()
        self._tmp.cleanup()


class TestPasoArchivos(_ConTkYCarpeta):
    def crear(self) -> PasoArchivos:
        paso = PasoArchivos(self.root, self.estado, mock.Mock())
        paso.al_mostrar()
        return paso

    def test_carpeta_vacia(self) -> None:
        paso = self.crear()
        datos = json.loads(paso.texto_pipeline.get("1.0", "end"))
        self.assertEqual(datos["max_issues"], 8)
        self.assertEqual(datos["executor"]["max_tokens"], 32000)
        self.assertIn("## Qué hace", paso.texto_claude_md.get("1.0", "end"))
        self.assertFalse(paso.puede_avanzar())
        paso.escribir()
        self.assertTrue((self.raiz / "pipeline.json").exists())
        self.assertTrue((self.raiz / "CLAUDE.md").exists())
        self.assertTrue(paso.puede_avanzar())

    def test_no_sobrescribe_sin_confirmar(self) -> None:
        (self.raiz / "pipeline.json").write_text("{}", encoding="utf-8")
        paso = self.crear()
        paso.escribir(confirmar=lambda: False)
        self.assertEqual((self.raiz / "pipeline.json").read_text(encoding="utf-8"), "{}")
        paso.escribir(confirmar=lambda: True)
        self.assertIn("planner", (self.raiz / "pipeline.json").read_text(encoding="utf-8"))

    def test_respeta_claude_md(self) -> None:
        (self.raiz / "CLAUDE.md").write_text("mío", encoding="utf-8")
        paso = self.crear()
        paso.escribir(confirmar=lambda: True)
        self.assertEqual((self.raiz / "CLAUDE.md").read_text(encoding="utf-8"), "mío")


class TestPasoClaves(_ConTkYCarpeta):
    def setUp(self) -> None:
        super().setUp()
        self.paso = PasoClaves(self.root, self.estado, mock.Mock())

    def _textos_variables(self) -> list[str]:
        return [
            str(w.cget("text"))
            for w in self.paso.marco_variables.winfo_children()
            if isinstance(w, ttk.Label)
        ]

    def _todos_los_textos(self) -> list[str]:
        textos: list[str] = []
        pendientes = list(self.paso.winfo_children())
        while pendientes:
            w = pendientes.pop()
            if isinstance(w, (ttk.Label, ttk.Button)):
                textos.append(str(w.cget("text")))
            pendientes.extend(w.winfo_children())
        return textos

    def _ignorado_si_gitignore(self, raiz) -> bool:
        return (Path(raiz) / ".gitignore").exists()

    def test_nunca_muestra_valores(self) -> None:
        with mock.patch("wizard.pasos.paso_claves.env_ignorado", return_value=False), \
                mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "secreto123"}):
            self.paso.al_mostrar()
        self.assertIs(self.paso.ignorado, False)
        self.assertFalse(self.paso.boton_gitignore.instate(["disabled"]))
        textos = self._textos_variables()
        self.assertTrue(any("DEEPSEEK_API_KEY" in t for t in textos))
        self.assertFalse(any("secreto123" in t for t in textos))
        self.assertNotIn("secreto123", self.paso.texto_instrucciones.get("1.0", "end"))

    def test_anadir_gitignore(self) -> None:
        with mock.patch("wizard.pasos.paso_claves.env_ignorado", return_value=False):
            self.paso.anadir_gitignore()
        lineas = (self.raiz / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".env", lineas)

    def test_aviso_anthropic(self) -> None:
        with mock.patch("wizard.pasos.paso_claves.env_ignorado", return_value=True), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x"}):
            self.paso.al_mostrar()
        self.assertTrue(self.paso.etiqueta_aviso.cget("text"))
        self.assertTrue(self.paso.boton_gitignore.instate(["disabled"]))

    def test_campos_enmascarados(self) -> None:
        with mock.patch("wizard.pasos.paso_claves.env_ignorado", return_value=True), \
                mock.patch.dict(os.environ):
            os.environ.pop("DEEPSEEK_API_KEY", None)
            self.paso.al_mostrar()
        self.assertIn("DEEPSEEK_API_KEY", self.paso.entradas)
        self.assertEqual(self.paso.entradas["DEEPSEEK_API_KEY"].cget("show"), "•")

    def test_guardar_crea_env(self) -> None:
        with mock.patch.dict(os.environ):
            os.environ.pop("DEEPSEEK_API_KEY", None)
            with mock.patch("wizard.pasos.paso_claves.env_ignorado", return_value=True), \
                    mock.patch("wizard.logica.entorno.env_ignorado", return_value=True):
                self.paso.al_mostrar()
                self.paso.entradas["DEEPSEEK_API_KEY"].insert(0, "secreto123")
                self.paso.guardar()
        self.assertEqual((self.raiz / ".env").read_text(encoding="utf-8"), "DEEPSEEK_API_KEY=secreto123\n")
        self.assertEqual(self.paso.entradas["DEEPSEEK_API_KEY"].get(), "")
        self.assertIn("Guardado en .env: DEEPSEEK_API_KEY", self.paso.etiqueta_guardado.cget("text"))
        self.assertFalse(any("secreto123" in t for t in self._todos_los_textos()))
        self.assertNotIn("secreto123", repr(self.estado))
        self.assertNotIn("secreto123", repr(vars(self.estado)))
        self.assertTrue(any("definida en .env" in t for t in self._textos_variables()))

    def test_guardar_anade_gitignore(self) -> None:
        with mock.patch(
            "wizard.pasos.paso_claves.env_ignorado", side_effect=self._ignorado_si_gitignore
        ), mock.patch(
            "wizard.logica.entorno.env_ignorado", side_effect=self._ignorado_si_gitignore
        ), mock.patch.dict(os.environ):
            os.environ.pop("DEEPSEEK_API_KEY", None)
            self.paso.al_mostrar()
            self.paso.entradas["DEEPSEEK_API_KEY"].insert(0, "secreto123")
            self.paso.guardar()
        lineas = (self.raiz / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".env", lineas)
        self.assertEqual((self.raiz / ".env").read_text(encoding="utf-8"), "DEEPSEEK_API_KEY=secreto123\n")
        self.assertEqual(self.paso.entradas["DEEPSEEK_API_KEY"].get(), "")

    def test_guardar_no_ignorado_no_escribe(self) -> None:
        with mock.patch("wizard.pasos.paso_claves.env_ignorado", return_value=False), \
                mock.patch("wizard.logica.entorno.env_ignorado", return_value=False), \
                mock.patch("wizard.pasos.paso_claves.anadir_env_a_gitignore", return_value=True), \
                mock.patch.dict(os.environ):
            os.environ.pop("DEEPSEEK_API_KEY", None)
            self.paso.al_mostrar()
            self.paso.entradas["DEEPSEEK_API_KEY"].insert(0, "secreto123")
            self.paso.guardar()
        self.assertFalse((self.raiz / ".env").exists())
        self.assertFalse(any("secreto123" in t for t in self._todos_los_textos()))

    def test_guardar_salto_linea(self) -> None:
        with mock.patch("wizard.pasos.paso_claves.env_ignorado", return_value=True), \
                mock.patch("wizard.logica.entorno.env_ignorado", return_value=True), \
                mock.patch.dict(os.environ):
            os.environ.pop("DEEPSEEK_API_KEY", None)
            self.paso.al_mostrar()
            self.paso.entradas["DEEPSEEK_API_KEY"].insert(0, "sec\nreto")
            self.paso.guardar()
        self.assertFalse((self.raiz / ".env").exists())
        self.assertTrue(self.paso.etiqueta_guardado.cget("text").startswith("No se ha guardado"))
        textos = self._todos_los_textos()
        self.assertFalse(any("sec\nreto" in t for t in textos))
        self.assertFalse(any("reto" in t for t in textos))

    def test_aviso_entorno(self) -> None:
        with mock.patch("wizard.pasos.paso_claves.env_ignorado", return_value=True), \
                mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "secreto123"}):
            self.paso.al_mostrar()
        textos = self._textos_variables()
        self.assertTrue(any("usará la del entorno" in t for t in textos))
        self.assertFalse(any("secreto123" in t for t in textos))


if __name__ == "__main__":
    unittest.main()
