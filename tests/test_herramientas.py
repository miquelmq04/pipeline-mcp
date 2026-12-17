import unittest

from pipeline_mcp.mcp.herramientas import NOMBRES, todas
from pipeline_mcp.mcp.protocolo import procesar


class TestHerramientas(unittest.TestCase):
    def test_nombres_esperados(self):
        herramientas = todas()
        self.assertEqual({h.nombre for h in herramientas}, set(NOMBRES))
        self.assertEqual(len(herramientas), 15)

    def test_esquemas_y_descripciones(self):
        for herramienta in todas():
            with self.subTest(herramienta=herramienta.nombre):
                self.assertTrue(herramienta.descripcion)
                self.assertGreaterEqual(len(herramienta.descripcion), 40)
                self.assertEqual(herramienta.esquema["type"], "object")
                self.assertIsInstance(herramienta.esquema["properties"], dict)
                for requisito in herramienta.esquema["required"]:
                    self.assertIn(requisito, herramienta.esquema["properties"])
                self.assertTrue(callable(herramienta.funcion))

    def test_propiedades_sensibles_prohibidas(self):
        prohibidas = {"valor", "clave", "key", "api_key", "secreto"}
        for herramienta in todas():
            with self.subTest(herramienta=herramienta.nombre):
                propiedades = herramienta.esquema.get("properties", {})
                self.assertTrue(prohibidas.isdisjoint(propiedades))

    def test_tools_list(self):
        respuesta = procesar(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            todas(),
        )
        self.assertNotIn("error", respuesta)
        resultado = respuesta["result"]
        herramientas = (
            resultado["tools"] if isinstance(resultado, dict) else resultado
        )
        self.assertEqual(len(herramientas), 15)
        for herramienta in herramientas:
            self.assertIn("name", herramienta)
            self.assertIn("description", herramienta)
            self.assertIn("inputSchema", herramienta)

    def test_descripciones_sin_anthropic_api_key(self):
        for herramienta in todas():
            with self.subTest(herramienta=herramienta.nombre):
                self.assertNotIn("ANTHROPIC_API_KEY", herramienta.descripcion)


if __name__ == "__main__":
    unittest.main()
