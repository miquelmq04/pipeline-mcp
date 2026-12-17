import contextlib
import io
import json
import unittest

from pipeline_mcp.mcp.protocolo import (
    ErrorHerramienta,
    Herramienta,
    NOMBRE_SERVIDOR,
    VERSION_PROTOCOLO,
    VERSION_SERVIDOR,
    procesar,
    servir,
)


def _herramientas():
    def falla(_argumentos):
        raise ErrorHerramienta("Algo ha ido mal")

    def rompe(_argumentos):
        raise RuntimeError("x")

    return [
        Herramienta(
            "eco",
            "Devuelve el texto recibido.",
            {
                "type": "object",
                "properties": {"texto": {"type": "string"}},
                "required": ["texto"],
            },
            lambda a: {"eco": a["texto"]},
        ),
        Herramienta("falla", "Lanza un error previsto.", {"type": "object"}, falla),
        Herramienta("rompe", "Lanza un error inesperado.", {"type": "object"}, rompe),
    ]


class TestProtocolo(unittest.TestCase):
    def setUp(self):
        self.herramientas = _herramientas()

    def _peticion(self, metodo, params=None, id_=1):
        mensaje = {"jsonrpc": "2.0", "id": id_, "method": metodo}
        if params is not None:
            mensaje["params"] = params
        return procesar(mensaje, self.herramientas)

    def test_initialize_con_protocol_version(self):
        respuesta = self._peticion("initialize", {"protocolVersion": "2024-11-05"})
        resultado = respuesta["result"]
        self.assertEqual(resultado["protocolVersion"], "2024-11-05")
        self.assertEqual(
            resultado["serverInfo"],
            {"name": NOMBRE_SERVIDOR, "version": VERSION_SERVIDOR},
        )
        self.assertEqual(resultado["capabilities"], {"tools": {}})

    def test_initialize_sin_protocol_version(self):
        respuesta = self._peticion("initialize")
        self.assertEqual(respuesta["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(respuesta["result"]["protocolVersion"], VERSION_PROTOCOLO)

    def test_ping_con_id_cero(self):
        respuesta = self._peticion("ping", id_=0)
        self.assertEqual(respuesta["result"], {})
        self.assertEqual(respuesta["id"], 0)

    def test_notificacion_Devuelve_none(self):
        mensaje = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        self.assertIsNone(procesar(mensaje, self.herramientas))

    def test_metodo_desconocido(self):
        respuesta = self._peticion("metodo/inexistente", id_=3)
        self.assertEqual(respuesta["error"]["code"], -32601)
        self.assertEqual(respuesta["id"], 3)

    def test_json_no_valido(self):
        respuesta = procesar("{roto", self.herramientas)
        self.assertEqual(respuesta["error"]["code"], -32700)
        self.assertIsNone(respuesta["id"])

    def test_tools_list(self):
        respuesta = self._peticion("tools/list")
        herramientas = respuesta["result"]["tools"]
        self.assertEqual(len(herramientas), 3)
        eco = herramientas[0]
        self.assertEqual(eco["name"], "eco")
        self.assertIn("description", eco)
        self.assertIn("inputSchema", eco)
        self.assertEqual(eco["inputSchema"]["required"], ["texto"])

    def test_tools_call_eco(self):
        respuesta = self._peticion(
            "tools/call", {"name": "eco", "arguments": {"texto": "ñ"}}
        )
        resultado = respuesta["result"]
        self.assertNotIn("isError", resultado)
        texto = resultado["content"][0]["text"]
        self.assertEqual(json.loads(texto), {"eco": "ñ"})

    def test_tools_call_herramienta_desconocida(self):
        self._comprobar_error_de_herramienta({"name": "no_existe"})

    def test_tools_call_sin_nombre(self):
        self._comprobar_error_de_herramienta({"arguments": {}})

    def test_tools_call_argumento_faltante(self):
        self._comprobar_error_de_herramienta({"name": "eco", "arguments": {}})

    def test_tools_call_error_previsto(self):
        resultado = self._comprobar_error_de_herramienta({"name": "falla"})
        self.assertEqual(resultado["content"][0]["text"], "Algo ha ido mal")

    def test_tools_call_error_inesperado(self):
        with contextlib.redirect_stderr(io.StringIO()):
            resultado = self._comprobar_error_de_herramienta({"name": "rompe"})
        self.assertEqual(
            resultado["content"][0]["text"], "Error inesperado en rompe: x"
        )

    def _comprobar_error_de_herramienta(self, params):
        respuesta = self._peticion("tools/call", params)
        self.assertIn("result", respuesta)
        self.assertNotIn("error", respuesta)
        resultado = respuesta["result"]
        self.assertTrue(resultado.get("isError"))
        return resultado

    def test_servir(self):
        lineas_entrada = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            "",
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
        ]
        entrada = io.StringIO("\n".join(lineas_entrada) + "\n")
        salida = io.StringIO()

        servir(entrada, salida, self.herramientas)

        salida_lineas = salida.getvalue().splitlines()
        self.assertEqual(len(salida_lineas), 2)
        respuestas = [json.loads(linea) for linea in salida_lineas]
        self.assertEqual(respuestas[0]["id"], 1)
        self.assertEqual(respuestas[1]["id"], 2)
        self.assertEqual(respuestas[1]["result"], {})

    def test_procesar_peticion_no_valida(self):
        respuesta = procesar({"jsonrpc": "2.0", "id": 7}, self.herramientas)
        self.assertEqual(respuesta["error"]["code"], -32600)
        self.assertEqual(respuesta["id"], 7)


if __name__ == "__main__":
    unittest.main()
