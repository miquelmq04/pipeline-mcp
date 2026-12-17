import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FALSO = str(RAIZ / "tests" / "orquestrador_falso.py")

EXECUTOR_DEEPSEEK = {
    "provider": "openai_compat",
    "model": "deepseek-v4-flash",
    "base_url": "https://api.deepseek.com",
    "key_env": "DEEPSEEK_API_KEY",
}

_NO_ENCONTRADO = object()


def _buscar(datos, clave):
    if isinstance(datos, dict):
        if clave in datos:
            return datos[clave]
        for valor in datos.values():
            encontrado = _buscar(valor, clave)
            if encontrado is not _NO_ENCONTRADO:
                return encontrado
    elif isinstance(datos, list):
        for valor in datos:
            encontrado = _buscar(valor, clave)
            if encontrado is not _NO_ENCONTRADO:
                return encontrado
    return _NO_ENCONTRADO


class ClienteMCP:
    def __init__(self):
        entorno = dict(
            os.environ,
            PYTHONUTF8="1",
            PYTHONIOENCODING="utf-8",
            PIPELINE_ORQUESTRADOR=FALSO,
        )
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "pipeline_mcp.mcp"],
            cwd=str(RAIZ),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=entorno,
        )
        self.cola = queue.Queue()
        self.lineas = []
        self._id = 0
        self._cerrado = False
        self._codigo = None
        self._tiempo = None
        self._hilo_salida = threading.Thread(
            target=self._leer_stdout, daemon=True
        )
        self._hilo_salida.start()
        self._hilo_error = threading.Thread(
            target=self._drenar_stderr, daemon=True
        )
        self._hilo_error.start()

    def _leer_stdout(self):
        try:
            while True:
                linea = self.proc.stdout.readline()
                if not linea:
                    break
                self.lineas.append(linea)
                self.cola.put(linea)
        except Exception:
            pass

    def _drenar_stderr(self):
        try:
            while True:
                linea = self.proc.stderr.readline()
                if not linea:
                    break
        except Exception:
            pass

    def enviar_linea(self, texto):
        self.proc.stdin.write(texto + "\n")
        self.proc.stdin.flush()

    def peticion(self, metodo, params=None):
        self._id += 1
        ident = self._id
        mensaje = {"jsonrpc": "2.0", "id": ident, "method": metodo}
        if params is not None:
            mensaje["params"] = params
        self.enviar_linea(json.dumps(mensaje))
        linea = self.cola.get(timeout=30)
        datos = json.loads(linea)
        if datos.get("id") != ident:
            raise AssertionError(
                f"id inesperado en respuesta: {datos.get('id')!r} != {ident}"
            )
        return datos

    def notificar(self, metodo):
        mensaje = {"jsonrpc": "2.0", "method": metodo}
        self.enviar_linea(json.dumps(mensaje))

    def llamar(self, nombre, argumentos):
        respuesta = self.peticion(
            "tools/call", {"name": nombre, "arguments": argumentos}
        )
        resultado = respuesta.get("result", {})
        es_error = bool(resultado.get("isError", False))
        contenido = resultado.get("content") or []
        texto = contenido[0].get("text", "") if contenido else ""
        if es_error:
            return texto, True
        try:
            return json.loads(texto), False
        except (json.JSONDecodeError, TypeError):
            return texto, False

    def cerrar(self):
        if self._cerrado:
            return self._codigo, self._tiempo
        self._cerrado = True
        inicio = time.monotonic()
        try:
            if self.proc.stdin is not None:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        fin = time.monotonic()
        self._codigo = self.proc.returncode
        self._tiempo = fin - inicio
        self._hilo_salida.join(timeout=5)
        self._hilo_error.join(timeout=5)
        return self._codigo, self._tiempo


class TestMCPE2E(unittest.TestCase):
    def test_sesion_completa(self):
        temporal = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporal.cleanup)
        repo = Path(temporal.name)

        for comando in (
            ["git", "init", "-q"],
            ["git", "config", "user.email", "test@example.com"],
            ["git", "config", "user.name", "Test"],
            ["git", "config", "core.autocrlf", "false"],
        ):
            subprocess.run(
                comando,
                cwd=str(repo),
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        (repo / "tests").mkdir()
        (repo / "tests" / "test_x.py").write_text(
            "def test_ok():\n    assert True\n", encoding="utf-8"
        )

        cliente = ClienteMCP()
        self.addCleanup(cliente.cerrar)

        # (1) initialize
        init = cliente.peticion(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        )
        self.assertEqual(init["result"]["serverInfo"]["name"], "pipeline")
        self.assertEqual(init["result"]["capabilities"].get("tools"), {})

        # (2) initialized + ping
        cliente.notificar("notifications/initialized")
        ping = cliente.peticion("ping")
        self.assertEqual(ping["result"], {})

        # (3) tools/list
        herramientas = cliente.peticion("tools/list")["result"]["tools"]
        self.assertEqual(len(herramientas), 15)
        nombres = {h["name"] for h in herramientas}
        self.assertIn("planificar", nombres)
        self.assertIn("pedir_clave", nombres)

        # (4) JSON invalido
        cliente.enviar_linea("{roto")
        linea_error = cliente.cola.get(timeout=30)
        datos_error = json.loads(linea_error)
        self.assertIsNone(datos_error.get("id"))
        self.assertEqual(datos_error["error"]["code"], -32700)

        # (5) metodo desconocido
        desconocido = cliente.peticion("no/existe")
        self.assertEqual(desconocido["error"]["code"], -32601)

        # (6) tool desconocida
        _, es_error = cliente.llamar("no_existe", {})
        self.assertTrue(es_error)

        # (7) detectar_tests sin repo
        _, es_error = cliente.llamar("detectar_tests", {})
        self.assertTrue(es_error)

        # (8) requisitos y commit inicial
        requisitos, es_error = cliente.llamar(
            "comprobar_requisitos", {"repo": str(repo)}
        )
        self.assertFalse(es_error, requisitos)
        self.assertIs(_buscar(requisitos, "todo_correcto"), False)

        commit, es_error = cliente.llamar(
            "crear_commit_inicial", {"repo": str(repo)}
        )
        if es_error:
            commit, es_error = cliente.llamar(
                "crear_commit_inicial",
                {"repo": str(repo), "mensaje": "Inicial"},
            )
        self.assertFalse(es_error, commit)
        self.assertIs(_buscar(commit, "creado"), True)

        requisitos, es_error = cliente.llamar(
            "comprobar_requisitos", {"repo": str(repo)}
        )
        self.assertFalse(es_error, requisitos)
        self.assertIs(_buscar(requisitos, "todo_correcto"), True)

        # (9) detectar_tests con repo
        tests, es_error = cliente.llamar(
            "detectar_tests", {"repo": str(repo)}
        )
        self.assertFalse(es_error, tests)
        self.assertIs(_buscar(tests, "encontrado"), True)

        # (10) escribir configuracion
        config, es_error = cliente.llamar(
            "escribir_configuracion",
            {
                "repo": str(repo),
                "planner": {"provider": "claude_cli", "model": "opus"},
                "executor": EXECUTOR_DEEPSEEK,
            },
        )
        self.assertFalse(es_error, config)
        escritos = _buscar(config, "escritos")
        self.assertIsInstance(escritos, list, config)
        rutas = [
            e if isinstance(e, str) else json.dumps(e, ensure_ascii=False)
            for e in escritos
        ]
        self.assertTrue(
            any("pipeline.json" in r.replace("\\", "/") for r in rutas),
            config,
        )
        self.assertTrue(list(repo.rglob("pipeline.json")))

        # (11) preparar_env
        env, es_error = cliente.llamar(
            "preparar_env", {"repo": str(repo)}
        )
        self.assertFalse(es_error, env)
        self.assertIs(_buscar(env, "env_ignorado"), True)

        # (12) estado_claves
        claves, es_error = cliente.llamar(
            "estado_claves", {"repo": str(repo)}
        )
        if es_error or "DEEPSEEK_API_KEY" not in json.dumps(
            claves, ensure_ascii=False
        ):
            claves2, es_error2 = cliente.llamar("estado_claves", {})
            if not es_error2:
                claves, es_error = claves2, es_error2
        self.assertFalse(es_error, claves)
        self.assertIn(
            "DEEPSEEK_API_KEY", json.dumps(claves, ensure_ascii=False)
        )

        # (13) planificar y esperar a estado_proceso
        inicio = time.monotonic()
        plan, es_error = cliente.llamar(
            "planificar", {"repo": str(repo), "peticion": "prueba"}
        )
        self.assertFalse(es_error, plan)
        proceso = _buscar(plan, "proceso")
        if proceso is _NO_ENCONTRADO:
            proceso = plan

        estado = None
        while time.monotonic() - inicio < 30:
            estado_actual, es_error = cliente.llamar(
                "estado_proceso", {"proceso": proceso}
            )
            if es_error:
                self.fail(f"estado_proceso fallo: {estado_actual!r}")
            if _buscar(estado_actual, "terminado") is True:
                estado = estado_actual
                break
            time.sleep(0.2)
        self.assertIsNotNone(estado, "estado_proceso no termino en 30 s")
        self.assertEqual(_buscar(estado, "codigo_salida"), 0)

        run_id = _buscar(estado, "run_id")
        if run_id is _NO_ENCONTRADO:
            run_id = _buscar(plan, "run_id")

        # (14) leer_plan
        plan_leido = None
        err_plan = None
        for argumentos in (
            {"repo": str(repo)},
            {"repo": str(repo), "run_id": "20261231-120000"},
            {"proceso": proceso},
            {"repo": str(repo), "proceso": proceso},
        ):
            plan_leido, err_plan = cliente.llamar(
                "leer_plan", argumentos
            )
            if not err_plan:
                texto_plan = (
                    plan_leido
                    if isinstance(plan_leido, str)
                    else json.dumps(plan_leido, ensure_ascii=False)
                )
                if "Primera issue" in texto_plan:
                    break
        self.assertFalse(err_plan, plan_leido)
        texto_plan = (
            plan_leido
            if isinstance(plan_leido, str)
            else json.dumps(plan_leido, ensure_ascii=False)
        )
        self.assertIn("Primera issue", texto_plan)

        if run_id is _NO_ENCONTRADO:
            run_id = _buscar(plan_leido, "run_id")
        self.assertEqual(run_id, "20261231-120000")

        # (15) cerrar
        codigo, transcurrido = cliente.cerrar()
        self.assertEqual(codigo, 0)
        self.assertLess(transcurrido, 10)

        # Todas las lineas recibidas por stdout deben ser JSON-RPC valido
        self.assertTrue(cliente.lineas)
        for linea in cliente.lineas:
            datos = json.loads(linea)
            self.assertEqual(datos.get("jsonrpc"), "2.0")


if __name__ == "__main__":
    unittest.main()
