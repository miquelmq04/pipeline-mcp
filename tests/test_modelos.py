"""Tests de la lógica de modelos del asistente."""

import unittest

from pipeline_mcp.logica.modelos import (
    ACCESO_ANTHROPIC,
    ACCESO_CLI,
    ACCESO_OPENAI,
    ACCESO_SUSCRIPCION,
    CLAVE_ANTHROPIC,
    CLAVE_PROHIBIDA,
    NOMBRES_ACCESO,
    PREAJUSTES_DIRECTORA,
    PREAJUSTES_EJECUTORA,
    Preajuste,
    acceso_de_config,
    construir_config,
    usa_suscripcion,
    validar_config,
    variables_necesarias,
)

try:
    from pipeline_mcp.logica.estado import EstadoAsistente
except ImportError:  # pragma: no cover
    from pipeline_mcp.logica import EstadoAsistente


class TestConstantes(unittest.TestCase):
    def test_nombres_acceso(self):
        self.assertEqual(
            set(NOMBRES_ACCESO),
            {
                ACCESO_SUSCRIPCION,
                ACCESO_ANTHROPIC,
                ACCESO_OPENAI,
                ACCESO_CLI,
            },
        )
        self.assertEqual(CLAVE_ANTHROPIC, "PIPELINE_ANTHROPIC_KEY")
        self.assertEqual(CLAVE_PROHIBIDA, "ANTHROPIC_API_KEY")


class TestConstruirConfig(unittest.TestCase):
    def test_suscripcion(self):
        config = construir_config(ACCESO_SUSCRIPCION, modelo="  opus  ")
        self.assertEqual(config, {"provider": "claude_cli", "model": "opus"})

    def test_anthropic_fuerza_clave(self):
        config = construir_config(
            ACCESO_ANTHROPIC,
            modelo=" claude-opus-5-5 ",
            key_env="OTRA_CLAVE",
        )
        self.assertEqual(
            config,
            {
                "provider": "anthropic",
                "model": "claude-opus-5-5",
                "key_env": "PIPELINE_ANTHROPIC_KEY",
            },
        )

    def test_openai_compat(self):
        config = construir_config(
            ACCESO_OPENAI,
            modelo=" deepseek-v4-flash ",
            base_url=" https://api.deepseek.com ",
            key_env=" DEEPSEEK_API_KEY ",
        )
        self.assertEqual(
            config,
            {
                "provider": "openai_compat",
                "model": "deepseek-v4-flash",
                "base_url": "https://api.deepseek.com",
                "key_env": "DEEPSEEK_API_KEY",
            },
        )

    def test_cli_sin_modelo(self):
        config = construir_config(ACCESO_CLI, orden="  mi-cli --code  ")
        self.assertEqual(config, {"provider": "cli", "command": "mi-cli --code"})
        self.assertNotIn("model", config)

    def test_cli_con_modelo(self):
        config = construir_config(ACCESO_CLI, modelo=" m1 ", orden="mi-cli")
        self.assertEqual(
            config,
            {"provider": "cli", "command": "mi-cli", "model": "m1"},
        )

    def test_acceso_desconocido(self):
        with self.assertRaises(ValueError):
            construir_config("desconocido", modelo="x")


class TestAccesoDeConfig(unittest.TestCase):
    def test_ida_y_vuelta(self):
        casos = [
            (ACCESO_SUSCRIPCION, {"modelo": "opus"}),
            (ACCESO_ANTHROPIC, {"modelo": "claude-opus-5-5"}),
            (
                ACCESO_OPENAI,
                {
                    "modelo": "deepseek-v4-flash",
                    "base_url": "https://api.deepseek.com",
                    "key_env": "DEEPSEEK_API_KEY",
                },
            ),
            (ACCESO_CLI, {"orden": "mi-cli"}),
        ]
        for acceso, kwargs in casos:
            with self.subTest(acceso=acceso):
                config = construir_config(acceso, **kwargs)
                self.assertEqual(acceso_de_config(config), acceso)

    def test_provider_desconocido_devuelve_suscripcion(self):
        self.assertEqual(
            acceso_de_config({"provider": "raro"}), ACCESO_SUSCRIPCION
        )


class TestValidarConfig(unittest.TestCase):
    def test_preajustes_validos_excepto_openrouter(self):
        for preajuste in PREAJUSTES_DIRECTORA:
            if not preajuste.config:
                continue
            with self.subTest(preajuste=preajuste.nombre):
                self.assertEqual(validar_config(preajuste.config), [])

        for preajuste in PREAJUSTES_EJECUTORA:
            if not preajuste.config or preajuste.pide_modelo:
                continue
            with self.subTest(preajuste=preajuste.nombre):
                self.assertEqual(validar_config(preajuste.config), [])

        openrouter = PREAJUSTES_EJECUTORA[1]
        self.assertTrue(openrouter.pide_modelo)
        self.assertEqual(validar_config(openrouter.config), ["Falta el modelo."])

    def test_modelo_vacio(self):
        for provider in ("claude_cli", "anthropic", "openai_compat"):
            with self.subTest(provider=provider):
                config = {"provider": provider, "model": ""}
                self.assertIn("Falta el modelo.", validar_config(config))

    def test_openai_compat_faltan_campos(self):
        errores = validar_config(
            {"provider": "openai_compat", "model": "m", "base_url": "", "key_env": ""}
        )
        self.assertIn("Falta la URL base.", errores)
        self.assertIn("Falta el nombre de la variable de la clave.", errores)

    def test_cli_sin_orden(self):
        self.assertIn("Falta la orden.", validar_config({"provider": "cli"}))

    def test_nombre_variable_invalido(self):
        errores = validar_config(
            {
                "provider": "openai_compat",
                "model": "m",
                "base_url": "https://x",
                "key_env": "1 MALA",
            }
        )
        self.assertEqual(errores, ["El nombre de la variable no es válido."])

    def test_clave_prohibida(self):
        errores = validar_config(
            {
                "provider": "openai_compat",
                "model": "m",
                "base_url": "https://x",
                "key_env": "ANTHROPIC_API_KEY",
            }
        )
        self.assertEqual(
            errores, ["No uses ANTHROPIC_API_KEY: usa PIPELINE_ANTHROPIC_KEY."]
        )

    def test_proveedor_desconocido(self):
        self.assertEqual(
            validar_config({"provider": "raro"}), ["Proveedor desconocido."]
        )


class TestVariablesYPreajustes(unittest.TestCase):
    def test_variables_necesarias_por_defecto(self):
        estado = EstadoAsistente()
        self.assertEqual(
            variables_necesarias(estado.planner, estado.executor),
            ["DEEPSEEK_API_KEY"],
        )

    def test_variables_necesarias_sin_repetir_y_ordenadas(self):
        configs = [
            {"provider": "openai_compat", "key_env": "Z_KEY"},
            {"provider": "openai_compat", "key_env": "A_KEY"},
            {"provider": "openai_compat", "key_env": "Z_KEY"},
            {"provider": "claude_cli"},
        ]
        self.assertEqual(variables_necesarias(*configs), ["A_KEY", "Z_KEY"])

    def test_usa_suscripcion(self):
        cli = construir_config(ACCESO_SUSCRIPCION, modelo="opus")
        api = construir_config(ACCESO_ANTHROPIC, modelo="claude-opus-5-5")
        self.assertTrue(usa_suscripcion(cli))
        self.assertTrue(usa_suscripcion(api, cli))
        self.assertFalse(usa_suscripcion(api))
        self.assertFalse(usa_suscripcion())

    def test_ningun_preajuste_sugiere_clave_prohibida(self):
        for preajuste in PREAJUSTES_DIRECTORA + PREAJUSTES_EJECUTORA:
            with self.subTest(preajuste=preajuste.nombre):
                self.assertNotIn("ANTHROPIC_API_KEY", repr(preajuste.config))
                self.assertNotIn("ANTHROPIC_API_KEY", preajuste.nombre)

    def test_preajustes_por_defecto_coinciden_con_estado(self):
        estado = EstadoAsistente()
        self.assertEqual(PREAJUSTES_DIRECTORA[0].config, estado.planner)
        self.assertEqual(PREAJUSTES_EJECUTORA[0].config, estado.executor)

    def test_preajuste_personalizado_tiene_config_vacia(self):
        self.assertEqual(PREAJUSTES_DIRECTORA[-1], Preajuste("Personalizado"))
        self.assertEqual(PREAJUSTES_EJECUTORA[-1].config, {})


if __name__ == "__main__":
    unittest.main()
