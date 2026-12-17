import tkinter as tk
import unittest
from unittest.mock import Mock

from wizard.logica.estado import EstadoAsistente
from wizard.pasos.base import PasoEnConstruccion


class TestPasosBase(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Sin pantalla disponible")
        self.root.withdraw()

    def tearDown(self) -> None:
        if getattr(self, "root", None) is not None:
            self.root.destroy()

    def test_paso_en_construccion(self) -> None:
        paso = PasoEnConstruccion(self.root, EstadoAsistente(), Mock())
        self.assertEqual(paso.titulo, "En construcción")
        self.assertTrue(paso.puede_avanzar())
        self.assertGreater(len(paso.winfo_children()), 0)

    def test_notificar_cambio_llama_callback(self) -> None:
        callback = Mock()
        paso = PasoEnConstruccion(self.root, EstadoAsistente(), callback)
        paso.notificar_cambio()
        callback.assert_called_once()
