import tkinter as tk
import unittest
import unittest.mock

from wizard.logica.estado import EstadoAsistente
from wizard.logica.requisitos import Comprobacion
from wizard.pasos.paso_repositorio import PasoRepositorio

OK = [
    Comprobacion("Python", True, "x"),
    Comprobacion("Git", True, "x"),
    Comprobacion("Carpeta", True, "x"),
    Comprobacion("Repositorio git", True, "x"),
]
MAL = OK[:3] + [Comprobacion("Repositorio git", False, "no")]


class TestPasoRepositorio(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Sin pantalla disponible")
        self.root.withdraw()
        self.estado = EstadoAsistente()
        self.cb = unittest.mock.Mock()
        self.paso = PasoRepositorio(self.root, self.estado, self.cb)

    def tearDown(self) -> None:
        self.root.destroy()

    def test_no_puede_avanzar_al_empezar(self) -> None:
        self.assertFalse(self.paso.puede_avanzar())

    def test_comprobar_correcto(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=OK,
        ) as mock_comprobar:
            with unittest.mock.patch(
                "wizard.pasos.paso_repositorio.obtener_raiz_repo",
                return_value="C:\\raiz",
            ):
                self.paso.var_ruta.set("C:/repo")
                self.paso.comprobar()
                mock_comprobar.assert_called_once_with("C:/repo")
        self.assertEqual(self.estado.ruta_repo, "C:/repo")
        self.assertEqual(self.estado.raiz_repo, "C:\\raiz")
        self.assertIn("C:\\raiz", self.paso.etiqueta_raiz.cget("text"))
        self.assertTrue(self.estado.requisitos_ok)
        self.assertTrue(self.paso.puede_avanzar())
        self.assertEqual(len(self.paso.marco_resultados.winfo_children()), 4)
        self.assertTrue(self.cb.called)

    def test_comprobar_incorrecto(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=MAL,
        ):
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
        self.assertFalse(self.estado.requisitos_ok)
        self.assertFalse(self.paso.puede_avanzar())

    def test_raiz_vacia_usa_ruta(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=OK,
        ), unittest.mock.patch(
            "wizard.pasos.paso_repositorio.obtener_raiz_repo",
            return_value="",
        ):
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
        self.assertEqual(self.estado.raiz_repo, "C:/repo")

    def test_incorrecto_no_llama_raiz(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=MAL,
        ), unittest.mock.patch(
            "wizard.pasos.paso_repositorio.obtener_raiz_repo",
        ) as mock_raiz:
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
        mock_raiz.assert_not_called()
        self.assertEqual(self.estado.raiz_repo, "")

    def test_cambiar_ruta_invalida_comprobacion(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=OK,
        ), unittest.mock.patch(
            "wizard.pasos.paso_repositorio.obtener_raiz_repo",
            return_value="C:\\raiz",
        ):
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
        self.assertTrue(self.estado.requisitos_ok)
        self.paso.var_ruta.set("C:/otro")
        self.assertFalse(self.estado.requisitos_ok)
        self.assertEqual(self.estado.raiz_repo, "")
        self.assertEqual(len(self.paso.marco_resultados.winfo_children()), 0)

    def test_app_primer_paso(self) -> None:
        import wizard.app

        self.assertIs(wizard.app.PASOS[0], PasoRepositorio)
