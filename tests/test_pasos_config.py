import tkinter as tk
import unittest
from unittest import mock

from wizard.logica.estado import EstadoAsistente
from wizard.pasos.paso_modelos import PasoModelos
from wizard.pasos.paso_tests import PasoTests


class _ConTk(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Sin pantalla disponible")
        self.root.withdraw()
        self.estado = EstadoAsistente(raiz_repo="C:/r")
        self.cb = mock.Mock()

    def tearDown(self) -> None:
        self.root.destroy()


class TestPasoModelos(_ConTk):
    def setUp(self) -> None:
        super().setUp()
        self.paso = PasoModelos(self.root, self.estado, self.cb)

    def test_por_defecto(self) -> None:
        self.assertTrue(self.paso.puede_avanzar())
        self.assertEqual(self.estado.planner, {"provider": "claude_cli", "model": "opus"})
        self.assertIn("recomendado", self.paso.selector_directora.var_preajuste.get())

    def test_openrouter_pide_modelo(self) -> None:
        ejecutora = self.paso.selector_ejecutora
        ejecutora.seleccionar_preajuste(1)
        self.assertFalse(self.paso.puede_avanzar())
        ejecutora.var_modelo.set("qwen/qwen3-coder")
        self.assertTrue(self.paso.puede_avanzar())
        self.assertEqual(self.estado.executor["base_url"], "https://openrouter.ai/api/v1")
        self.assertEqual(self.estado.executor["model"], "qwen/qwen3-coder")
        self.cb.assert_called()

    def test_anthropic_api_key_prohibida(self) -> None:
        self.paso.selector_ejecutora.var_key_env.set("ANTHROPIC_API_KEY")
        self.assertFalse(self.paso.puede_avanzar())
        self.assertIn("PIPELINE_ANTHROPIC_KEY", self.paso.selector_ejecutora.etiqueta_errores.cget("text"))

    def test_directora_por_api(self) -> None:
        self.paso.selector_directora.seleccionar_preajuste(2)
        self.assertEqual(self.estado.planner["key_env"], "PIPELINE_ANTHROPIC_KEY")
        self.assertEqual(self.estado.planner["model"], "claude-opus-5-5")

    def test_campos_desactivados_con_suscripcion(self) -> None:
        entradas = self.paso.selector_directora.entradas
        self.assertFalse(entradas["modelo"].instate(["disabled"]))
        self.assertTrue(entradas["key_env"].instate(["disabled"]))


class TestPasoTests(_ConTk):
    def setUp(self) -> None:
        super().setUp()
        self.paso = PasoTests(self.root, self.estado, self.cb)

    def test_detecta_una_sola_vez(self) -> None:
        with mock.patch("wizard.pasos.paso_tests.detectar_orden_tests", return_value="pytest") as detectar:
            self.paso.al_mostrar()
            self.assertEqual(self.paso.var_orden_tests.get(), "pytest")
            self.assertEqual(self.estado.test_command, "pytest")
            self.paso.al_mostrar()
            self.assertEqual(detectar.call_count, 1)

    def test_validaciones(self) -> None:
        with mock.patch("wizard.pasos.paso_tests.detectar_orden_tests", return_value="pytest"):
            self.paso.al_mostrar()
        self.paso.var_orden_tests.set("")
        self.assertTrue(self.paso.etiqueta_aviso.cget("text"))
        self.assertTrue(self.paso.puede_avanzar())
        self.paso.var_presupuesto.set("abc")
        self.assertFalse(self.paso.puede_avanzar())
        self.paso.var_presupuesto.set("5")
        self.assertTrue(self.paso.puede_avanzar())
        self.assertEqual(self.estado.budget_usd, 5.0)
        self.paso.vars_precios["deepseek-v4-flash"][0].set("0.5")
        self.assertEqual(self.estado.precios["deepseek-v4-flash"][0], 0.5)

    def test_modelo_nuevo_en_precios(self) -> None:
        self.estado.executor = {
            "provider": "openai_compat", "model": "qwen/qwen3-coder",
            "base_url": "https://openrouter.ai/api/v1", "key_env": "OPENROUTER_API_KEY",
        }
        with mock.patch("wizard.pasos.paso_tests.detectar_orden_tests", return_value=""):
            self.paso.al_mostrar()
        self.assertIn("qwen/qwen3-coder", self.paso.vars_precios)
        self.assertNotIn("opus", self.paso.vars_precios)


if __name__ == "__main__":
    unittest.main()
