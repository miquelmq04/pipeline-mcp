import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pipeline_mcp.logica.ejecucion import (
    Proceso,
    cambios_pendientes,
    commit_configuracion,
    extraer_run_id,
    leer_archivo_ejecucion,
    leer_presupuesto,
    listar_ejecuciones,
    orden_execute,
    orden_run,
)

FALSO = str(Path(__file__).resolve().parent / "orquestrador_falso.py")


def _repo_git() -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    for args in (
        ["init", "-q"],
        ["config", "user.email", "test@example.com"],
        ["config", "user.name", "Test"],
        ["config", "core.autocrlf", "false"],
    ):
        subprocess.run(["git", "-C", tmp.name, *args], check=True, capture_output=True)
    return tmp


def _escribir_estado(raiz: Path, run_id: str, peticion: str, estados: list[str]) -> None:
    carpeta = raiz / ".pipeline" / run_id
    carpeta.mkdir(parents=True)
    datos = {"request": peticion, "branch": f"ia/{run_id}", "issues": [{"status": s} for s in estados]}
    (carpeta / "state.json").write_text(json.dumps(datos), encoding="utf-8")


class OrdenesTests(unittest.TestCase):
    def test_orden_run_siempre_plan_only(self):
        orden = orden_run("o.py", "R", "haz algo", python="py")
        self.assertEqual(orden, ["py", "-u", "o.py", "run", "haz algo", "--repo", "R", "--plan-only"])
        self.assertNotIn("--yes", orden)

    def test_orden_execute(self):
        self.assertEqual(orden_execute("o.py", "R", "1", python="py"), ["py", "-u", "o.py", "execute", "1", "--repo", "R"])
        self.assertEqual(orden_execute("o.py", "R", "1")[0], sys.executable)

    def test_extraer_run_id(self):
        self.assertEqual(extraer_run_id("Pla guardat a C:\\r\\.pipeline\\20261217-192912\\issues.md"), "20261217-192912")
        self.assertEqual(extraer_run_id("Pla guardat a /r/.pipeline/20261217-192912/issues.md"), "20261217-192912")
        self.assertIsNone(extraer_run_id("Error: algo"))


class EjecucionesTests(unittest.TestCase):
    def test_listar(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            self.assertEqual(listar_ejecuciones(tmp), [])
            _escribir_estado(raiz, "20261201-100000", "antigua", ["done", "failed", "skipped"])
            _escribir_estado(raiz, "20261202-100000", "x" * 80, ["pending", "pending"])
            (raiz / ".pipeline" / "roto").mkdir()
            (raiz / ".pipeline" / "roto" / "state.json").write_text("{", encoding="utf-8")
            ejecuciones = listar_ejecuciones(tmp)
            self.assertEqual([e.run_id for e in ejecuciones], ["20261202-100000", "20261201-100000"])
            self.assertIn("plan sin ejecutar", ejecuciones[0].resumen)
            self.assertIn("…", ejecuciones[0].resumen)
            self.assertIn("1/3 hechas, 1 fallidas", ejecuciones[1].resumen)

    def test_leer_archivos_y_presupuesto(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(leer_archivo_ejecucion(tmp, "x", "report.md"))
            self.assertIsNone(leer_presupuesto(tmp))
            (Path(tmp) / "pipeline.json").write_text('{"budget_usd": 2.5}', encoding="utf-8")
            self.assertEqual(leer_presupuesto(tmp), 2.5)


class GitTests(unittest.TestCase):
    def test_cambios_y_commit_solo_configuracion(self):
        tmp = _repo_git()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        self.assertEqual(cambios_pendientes(tmp.name), [])
        (raiz / "pipeline.json").write_text("{}", encoding="utf-8")
        (raiz / "CLAUDE.md").write_text("# Proyecto con acentos: ñ", encoding="utf-8")
        (raiz / "código.py").write_text("x = 1\n", encoding="utf-8")
        (raiz / ".pipeline" / "1").mkdir(parents=True)
        (raiz / ".pipeline" / "1" / "state.json").write_text("{}", encoding="utf-8")
        pendientes = cambios_pendientes(tmp.name)
        self.assertEqual(sorted(pendientes), ["CLAUDE.md", "código.py", "pipeline.json"])
        ok, mensaje = commit_configuracion(tmp.name, pendientes)
        self.assertTrue(ok, mensaje)
        self.assertEqual(cambios_pendientes(tmp.name), ["código.py"])
        ok, _ = commit_configuracion(tmp.name, ["código.py"])
        self.assertFalse(ok)

    def test_carpeta_que_no_es_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(cambios_pendientes(tmp))


class ProcesoTests(unittest.TestCase):
    def test_lee_lineas_en_vivo(self):
        lineas, fin = [], threading.Event()
        codigos = []
        Proceso(
            [sys.executable, "-u", "-c", "print('uno'); print('dos ✓')"], "",
            al_linea=lineas.append,
            al_terminar=lambda c: (codigos.append(c), fin.set()),
        )
        self.assertTrue(fin.wait(10))
        self.assertEqual(lineas, ["uno", "dos ✓"])
        self.assertEqual(codigos, [0])

    def test_cancelar(self):
        fin = threading.Event()
        proceso = Proceso(
            [sys.executable, "-c", "import time; time.sleep(30)"], "",
            al_linea=lambda l: None, al_terminar=lambda c: fin.set(),
        )
        self.assertTrue(proceso.activo)
        proceso.cancelar()
        self.assertTrue(fin.wait(10))
        self.assertFalse(proceso.activo)

    def test_orden_inexistente(self):
        lineas, codigos = [], []
        Proceso(["no-existe-este-programa-xyz"], "", lineas.append, codigos.append)
        self.assertEqual(codigos, [None])
        self.assertTrue(lineas)


if __name__ == "__main__":
    unittest.main()
