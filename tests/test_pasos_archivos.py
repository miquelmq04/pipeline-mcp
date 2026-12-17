import json
import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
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
        return [str(w.cget("text")) for w in self.paso.marco_variables.winfo_children()]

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


if __name__ == "__main__":
    unittest.main()
