import importlib
import time
import tkinter as tk
import unittest
from unittest import mock

import wizard.app
from wizard.app import Asistente
from wizard.logica.estado import EstadoAsistente
from wizard.pasos.paso_diagnostico import PasoDiagnostico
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
        self.assertFalse(app.boton_siguiente.instate(["disabled"]))
        self.assertEqual(str(app.boton_siguiente.cget("text")), "Finalizar")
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

    def test_finalizar_cierra(self) -> None:
        app = self.crear([PasoEnConstruccion, PasoEnConstruccion])
        app.ir_siguiente()
        with mock.patch.object(app, "destroy") as mock_destroy:
            app.ir_siguiente()
        mock_destroy.assert_called_once()

    def test_finalizar_bloqueado(self) -> None:
        app = self.crear([PasoEnConstruccion, PasoBloqueado])
        app.ir_siguiente()
        self.assertTrue(app.boton_siguiente.instate(["disabled"]))
        with mock.patch.object(app, "destroy") as mock_destroy:
            app.ir_siguiente()
        mock_destroy.assert_not_called()

    def test_pasos_reales(self) -> None:
        nombres = [c.__name__ for c in wizard.app.PASOS]
        self.assertEqual(
            nombres,
            ["PasoRepositorio", "PasoModelos", "PasoTests", "PasoArchivos", "PasoClaves", "PasoDiagnostico", "PasoEjecutar"],
        )
        self.assertNotIn(PasoEnConstruccion, wizard.app.PASOS)


class TestPasoDiagnostico(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Sin pantalla disponible")
        self.root.withdraw()
        self.estado = EstadoAsistente(raiz_repo="C:/r")
        with mock.patch(
            "wizard.pasos.paso_diagnostico.cargar_ajustes",
            return_value={"ruta_orquestador": "C:/o.py"},
        ):
            self.paso = PasoDiagnostico(self.root, self.estado, mock.Mock())

    def tearDown(self) -> None:
        self.root.destroy()

    def test_ruta_inicial_de_ajustes(self) -> None:
        self.assertEqual(self.paso.var_ruta_orquestador.get(), "C:/o.py")

    def test_mostrar_salida(self) -> None:
        self.paso.mostrar_salida(0, "todo ok")
        texto = self.paso.texto_salida.get("1.0", "end")
        self.assertIn("todo ok", texto)
        self.assertIn("Código de salida: 0", texto)
        self.assertEqual(str(self.paso.texto_salida.cget("state")), "disabled")

    def test_ejecutar_en_hilo(self) -> None:
        with mock.patch("wizard.pasos.paso_diagnostico.cargar_ajustes", return_value={}), \
                mock.patch("wizard.pasos.paso_diagnostico.guardar_ajustes") as guardar, \
                mock.patch("wizard.pasos.paso_diagnostico.ejecutar_doctor", return_value=(0, "listo")) as doctor:
            self.paso.ejecutar()
            for _ in range(50):
                if not self.paso.ejecutando:
                    break
                self.root.update()
                time.sleep(0.05)
        self.assertFalse(self.paso.ejecutando)
        self.assertIn("listo", self.paso.texto_salida.get("1.0", "end"))
        doctor.assert_called_once_with("C:/o.py", "C:/r")
        self.assertEqual(guardar.call_args[0][0]["ruta_orquestador"], "C:/o.py")
        self.assertFalse(self.paso.boton_ejecutar.instate(["disabled"]))
