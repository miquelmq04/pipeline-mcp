import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.mcp import herramientas_procesos as hp
from pipeline_mcp.mcp.protocolo import ErrorHerramienta

FALSO = str(Path(__file__).resolve().parent / "orquestrador_falso.py")


class TestHerramientasProcesos(unittest.TestCase):
    def _esperar(self, id_, segundos=20):
        limite = time.monotonic() + segundos
        while time.monotonic() < limite:
            estado = hp.herramienta_estado_proceso(
                {"proceso": id_, "lineas": 500}
            )
            if estado["terminado"]:
                return estado
            time.sleep(0.1)
        self.fail(f"El proceso {id_} no ha terminado en {segundos} segundos.")

    def _planificar(self, tmp):
        lanzado = hp.herramienta_planificar(
            {
                "repo": tmp,
                "peticion": "haz algo",
                "orquestrador": FALSO,
            }
        )
        estado = self._esperar(lanzado["proceso"])
        self.assertEqual(estado["codigo_salida"], 0)
        self.assertEqual(estado["run_id"], "20261231-120000")
        return lanzado, estado

    def test_planificar_y_leer_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            lanzado, estado = self._planificar(tmp)

            self.assertIn("Pla guardat", "\n".join(estado["ultimas_lineas"]))
            registro = Path(lanzado["registro"])
            self.assertTrue(registro.is_file())
            self.assertEqual(
                registro.parent,
                Path(tmp) / ".pipeline" / "_procesos",
            )

            plan = hp.herramienta_leer_plan(
                {"repo": tmp, "run_id": "20261231-120000"}
            )
            self.assertIn("Primera issue", plan["plan"])

            with self.assertRaises(ErrorHerramienta):
                hp.herramienta_leer_informe(
                    {"repo": tmp, "run_id": "20261231-120000"}
                )

    def test_ejecutar_informe_y_listar(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._planificar(tmp)

            lanzado = hp.herramienta_ejecutar(
                {
                    "repo": tmp,
                    "run_id": "20261231-120000",
                    "orquestrador": FALSO,
                }
            )
            estado = self._esperar(lanzado["proceso"])
            self.assertEqual(estado["codigo_salida"], 0)
            self.assertEqual(estado["run_id"], "20261231-120000")

            informe = hp.herramienta_leer_informe(
                {"repo": tmp, "run_id": "20261231-120000"}
            )
            self.assertIn("Informe", informe["informe"])

            ejecuciones = hp.herramienta_listar_ejecuciones({"repo": tmp})[
                "ejecuciones"
            ]
            self.assertEqual(len(ejecuciones), 1)
            self.assertEqual(ejecuciones[0]["run_id"], "20261231-120000")
            self.assertEqual(ejecuciones[0]["hechas"], 1)
            self.assertNotIn(
                "_procesos",
                [e["run_id"] for e in ejecuciones],
            )

    def test_ejecutar_run_id_inexistente_o_no_valido(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ErrorHerramienta):
                hp.herramienta_ejecutar(
                    {
                        "repo": tmp,
                        "run_id": "20260101-000000",
                        "orquestrador": FALSO,
                    }
                )
            with self.assertRaises(ErrorHerramienta):
                hp.herramienta_ejecutar(
                    {
                        "repo": tmp,
                        "run_id": "../x",
                        "orquestrador": FALSO,
                    }
                )

    def test_estado_proceso_desconocido(self):
        with self.assertRaises(ErrorHerramienta):
            hp.herramienta_estado_proceso(
                {"proceso": "proceso-que-no-existe-123"}
            )

    def test_planificar_usa_variable_de_entorno(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"PIPELINE_ORQUESTRADOR": FALSO}):
                lanzado = hp.herramienta_planificar(
                    {"repo": tmp, "peticion": "haz algo"}
                )
                estado = self._esperar(lanzado["proceso"])
                self.assertEqual(estado["codigo_salida"], 0)
                self.assertEqual(estado["run_id"], "20261231-120000")

    def test_diagnostico(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "pipeline_mcp.mcp.herramientas_procesos.ejecutar_doctor",
                return_value=(0, "todo ok"),
            ):
                resultado = hp.herramienta_diagnostico(
                    {"repo": tmp, "orquestrador": FALSO}
                )
                self.assertEqual(
                    resultado,
                    {
                        "codigo_salida": 0,
                        "correcto": True,
                        "salida": "todo ok",
                    },
                )

            with patch(
                "pipeline_mcp.mcp.herramientas_procesos.ejecutar_doctor",
                return_value=(
                    None,
                    "No se encuentra orquestrador.py en: x",
                ),
            ):
                with self.assertRaises(ErrorHerramienta):
                    hp.herramienta_diagnostico(
                        {"repo": tmp, "orquestrador": FALSO}
                    )

    def test_planificar_no_anade_yes_ni_pr(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "pipeline_mcp.mcp.herramientas_procesos.subprocess.Popen"
            ) as popen:
                hp.herramienta_planificar(
                    {
                        "repo": tmp,
                        "peticion": "haz algo",
                        "orquestrador": FALSO,
                    }
                )
                self.assertTrue(popen.called)
                args, kwargs = popen.call_args
                orden = args[0]
                self.assertIn("--plan-only", orden)
                self.assertNotIn("--yes", orden)
                self.assertNotIn("--pr", orden)
                self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
                self.assertIn("stdout", kwargs)


if __name__ == "__main__":
    unittest.main()
