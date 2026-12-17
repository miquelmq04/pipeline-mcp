import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.mcp.herramientas_claves import (
    HERRAMIENTAS,
    herramienta_estado_claves,
    herramienta_pedir_clave,
    herramienta_preparar_env,
    lanzar_dialogo,
)
from pipeline_mcp.mcp.protocolo import ErrorHerramienta


def _esquema_de(herramienta) -> dict:
    if isinstance(herramienta, dict):
        candidatos = list(herramienta.values())
    else:
        candidatos = []
        for nombre in dir(herramienta):
            if nombre.startswith("_"):
                continue
            try:
                valor = getattr(herramienta, nombre)
            except Exception:
                continue
            if not callable(valor):
                candidatos.append(valor)
    for valor in candidatos:
        if isinstance(valor, dict) and "properties" in valor:
            return valor
    raise AssertionError("No se encuentra el esquema de la herramienta")


class TestHerramientasClaves(unittest.TestCase):
    def test_estado_claves_lee_pipeline_y_env_sin_revelar_valor(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "pipeline.json").write_text(
                json.dumps({"executor": {"key_env": "DEEPSEEK_API_KEY"}}),
                encoding="utf-8",
            )
            (repo / ".env").write_text("DEEPSEEK_API_KEY=supersecreto\n", encoding="utf-8")
            resultado = herramienta_estado_claves({"repo": tmp})
            entrada = next(
                v for v in resultado["variables"] if v["nombre"] == "DEEPSEEK_API_KEY"
            )
            self.assertTrue(entrada["en_env"])
            self.assertTrue(entrada["definida"])
            self.assertNotIn("supersecreto", json.dumps(resultado))

    def test_estado_claves_sin_pipeline_ni_variables(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ErrorHerramienta):
                herramienta_estado_claves({"repo": tmp})
            resultado = herramienta_estado_claves(
                {"repo": tmp, "variables": ["X_TEST_VAR"]}
            )
            self.assertEqual(
                [v["nombre"] for v in resultado["variables"]], ["X_TEST_VAR"]
            )

    def test_preparar_env_crea_gitignore_y_es_idempotente(self):
        with tempfile.TemporaryDirectory() as tmp:
            primera = herramienta_preparar_env({"repo": tmp})
            self.assertTrue(primera["anadido"])
            self.assertIn(
                ".env", (Path(tmp) / ".gitignore").read_text(encoding="utf-8")
            )
            segunda = herramienta_preparar_env({"repo": tmp})
            self.assertFalse(segunda["anadido"])

    def test_pedir_clave_estados(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "pipeline_mcp.mcp.herramientas_claves.lanzar_dialogo",
                return_value=subprocess.CompletedProcess([], 0, "", ""),
            ) as mock:
                resultado = herramienta_pedir_clave(
                    {"repo": tmp, "variable": "DEEPSEEK_API_KEY"}
                )
                self.assertEqual(resultado["estado"], "guardada")
                self.assertEqual(mock.call_args[0][1], "DEEPSEEK_API_KEY")
                self.assertEqual(
                    Path(mock.call_args[0][0]).resolve(), Path(tmp).resolve()
                )
            with patch(
                "pipeline_mcp.mcp.herramientas_claves.lanzar_dialogo",
                return_value=subprocess.CompletedProcess([], 1, "", ""),
            ):
                resultado = herramienta_pedir_clave(
                    {"repo": tmp, "variable": "DEEPSEEK_API_KEY"}
                )
                self.assertEqual(resultado["estado"], "cancelada")
            mensaje = "No se ha guardado la clave: git no ignora .env"
            with patch(
                "pipeline_mcp.mcp.herramientas_claves.lanzar_dialogo",
                return_value=subprocess.CompletedProcess([], 2, "", mensaje),
            ):
                resultado = herramienta_pedir_clave(
                    {"repo": tmp, "variable": "DEEPSEEK_API_KEY"}
                )
                self.assertEqual(resultado["estado"], "error")
                self.assertEqual(resultado["mensaje"], mensaje)
            with patch(
                "pipeline_mcp.mcp.herramientas_claves.lanzar_dialogo",
                side_effect=subprocess.TimeoutExpired([], 1),
            ):
                resultado = herramienta_pedir_clave(
                    {"repo": tmp, "variable": "DEEPSEEK_API_KEY"}
                )
                self.assertEqual(resultado["estado"], "error")

    def test_pedir_clave_rechaza_variable_prohibida_sin_llamar_al_dialogo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pipeline_mcp.mcp.herramientas_claves.lanzar_dialogo") as mock:
                with self.assertRaises(ErrorHerramienta):
                    herramienta_pedir_clave(
                        {"repo": tmp, "variable": "ANTHROPIC_API_KEY"}
                    )
                mock.assert_not_called()

    def test_lanzar_dialogo_usa_subproceso_seguro(self):
        with patch("pipeline_mcp.mcp.herramientas_claves.subprocess.run") as mock_run:
            lanzar_dialogo("R", "V")
            args, kwargs = mock_run.call_args
            self.assertEqual(
                args[0],
                [
                    sys.executable,
                    "-m",
                    "pipeline_mcp.mcp.dialogo_clave",
                    "--repo",
                    "R",
                    "--variable",
                    "V",
                ],
            )
            self.assertFalse(kwargs.get("shell", False))
            self.assertIs(kwargs["stdin"], subprocess.DEVNULL)

    def test_esquemas_no_aceptan_valores_de_clave(self):
        herramientas = (
            HERRAMIENTAS.values() if isinstance(HERRAMIENTAS, dict) else HERRAMIENTAS
        )
        for herramienta in herramientas:
            esquema = _esquema_de(herramienta)
            propiedades = esquema.get("properties", {})
            for prohibida in ("valor", "clave", "key", "secreto"):
                self.assertNotIn(prohibida, propiedades)


if __name__ == "__main__":
    unittest.main()
