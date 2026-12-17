import importlib
import tkinter as tk
import unittest

from wizard.app import Asistente
from wizard.pasos.base import PasoEnConstruccion


class PasoBloqueado(PasoEnConstruccion):
    def puede_avanzar(self) -> bool:
        return False


class TestAsistente(unittest.TestCase):
    def crear(self, pasos):
        try:
            app = Asistente(pasos=pasos)
        except tk.TclError:
            self.skipTest("Sin pantalla disponible")
        app.withdraw()
        self.addCleanup(app.destroy)
        return app

    def test_estado_inicial(self) -> None:
        app = self.crear([PasoEnConstruccion, PasoEnConstruccion])
        self.assertTrue(app.boton_anterior.instate(["disabled"]))
        self.assertFalse(app.boton_siguiente.instate(["disabled"]))
        self.assertTrue(app.etiqueta_titulo.cget("text").startswith("Paso 1 de 2"))

    def test_ir_siguiente(self) -> None:
        app = self.crear([PasoEnConstruccion, PasoEnConstruccion])
        app.ir_siguiente()
        self.assertEqual(app.navegador.indice, 1)
        self.assertTrue(app.boton_siguiente.instate(["disabled"]))
        self.assertFalse(app.boton_anterior.instate(["disabled"]))
        self.assertTrue(app.etiqueta_titulo.cget("text").startswith("Paso 2 de 2"))

    def test_ir_anterior(self) -> None:
        app = self.crear([PasoEnConstruccion, PasoEnConstruccion])
        app.ir_siguiente()
        app.ir_anterior()
        self.assertEqual(app.navegador.indice, 0)

    def test_paso_bloqueado(self) -> None:
        app = self.crear([PasoBloqueado, PasoEnConstruccion])
        self.assertTrue(app.boton_siguiente.instate(["disabled"]))
        app.ir_siguiente()
        self.assertEqual(app.navegador.indice, 0)

    def test_modulo_y_punto_de_entrada(self) -> None:
        self.assertEqual(Asistente.__module__, "wizard.app")
        modulo = importlib.import_module("wizard.__main__")
        self.assertTrue(hasattr(modulo, "main"))
