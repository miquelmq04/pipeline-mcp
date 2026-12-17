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
    Comprobacion("Primer commit", True, "x"),
]
MAL = OK[:3] + [Comprobacion("Repositorio git", False, "no")]
SIN_COMMIT = OK[:4] + [Comprobacion("Primer commit", False, "no")]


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
        self.assertEqual(len(self.paso.marco_resultados.winfo_children()), 5)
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

    def test_boton_commit_oculto_al_empezar(self) -> None:
        self.assertEqual(self.paso.boton_commit.winfo_manager(), "")

    def test_boton_commit_oculto_si_todo_ok(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=OK,
        ), unittest.mock.patch(
            "wizard.pasos.paso_repositorio.obtener_raiz_repo",
            return_value="C:/repo",
        ):
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
        self.assertEqual(self.paso.boton_commit.winfo_manager(), "")

    def test_boton_commit_oculto_si_repo_mal(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=MAL,
        ):
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
        self.assertEqual(self.paso.boton_commit.winfo_manager(), "")

    def test_boton_commit_visible_sin_commit(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=SIN_COMMIT,
        ):
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
        self.assertEqual(self.paso.boton_commit.winfo_manager(), "pack")
        self.assertFalse(self.estado.requisitos_ok)

    def test_crear_commit_ok(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            side_effect=[SIN_COMMIT, OK],
        ) as mock_comprobar, unittest.mock.patch(
            "wizard.pasos.paso_repositorio.obtener_raiz_repo",
            return_value="C:\\raiz",
        ), unittest.mock.patch(
            "wizard.pasos.paso_repositorio.crear_commit_inicial",
            return_value=(True, "Commit inicial creado."),
        ) as mock_commit:
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
            self.paso.crear_commit()
        mock_commit.assert_called_once_with("C:/repo")
        self.assertTrue(self.estado.requisitos_ok)
        self.assertEqual(self.paso.boton_commit.winfo_manager(), "")
        self.assertEqual(self.paso.etiqueta_error_commit.cget("text"), "")
        self.assertEqual(mock_comprobar.call_count, 2)

    def test_crear_commit_error(self) -> None:
        with unittest.mock.patch(
            "wizard.pasos.paso_repositorio.comprobar_requisitos",
            return_value=SIN_COMMIT,
        ) as mock_comprobar, unittest.mock.patch(
            "wizard.pasos.paso_repositorio.crear_commit_inicial",
            return_value=(False, "Please tell me who you are"),
        ):
            self.paso.var_ruta.set("C:/repo")
            self.paso.comprobar()
            self.paso.crear_commit()
        self.assertIn(
            "Please tell me who you are",
            str(self.paso.etiqueta_error_commit.cget("text")),
        )
        self.assertEqual(self.paso.boton_commit.winfo_manager(), "pack")
        self.assertFalse(self.estado.requisitos_ok)
        self.assertEqual(mock_comprobar.call_count, 2)

    def test_cambiar_ruta_borra_error(self) -> None:
        self.paso.mostrar_resultados(SIN_COMMIT)
        self.paso.etiqueta_error_commit.config(text="error")
        self.paso.var_ruta.set("C:/otro")
        self.assertEqual(str(self.paso.etiqueta_error_commit.cget("text")), "")
        self.assertEqual(self.paso.boton_commit.winfo_manager(), "")

    def test_app_primer_paso(self) -> None:
        import wizard.app

        self.assertIs(wizard.app.PASOS[0], PasoRepositorio)
