import unittest

from pipeline_mcp.mcp.tools import NOMBRES, todas
from pipeline_mcp.mcp.protocol import process


class TestHerramientas(unittest.TestCase):
    def test_nombres_esperados(self):
        herramientas = todas()
        self.assertEqual({h.name for h in herramientas}, set(NOMBRES))
        self.assertEqual(len(herramientas), 15)

    def test_esquemas_y_descripciones(self):
        for herramienta in todas():
            with self.subTest(herramienta=herramienta.name):
                self.assertTrue(herramienta.description)
                self.assertGreaterEqual(len(herramienta.description), 40)
                self.assertEqual(herramienta.input_schema["type"], "object")
                self.assertIsInstance(herramienta.input_schema["properties"], dict)
                for requisito in herramienta.input_schema["required"]:
                    self.assertIn(requisito, herramienta.input_schema["properties"])
                self.assertTrue(callable(herramienta.handler))

    def test_propiedades_sensibles_prohibidas(self):
        prohibidas = {"valor", "clave", "key", "api_key", "secreto"}
        for herramienta in todas():
            with self.subTest(herramienta=herramienta.name):
                propiedades = herramienta.input_schema.get("properties", {})
                self.assertTrue(prohibidas.isdisjoint(propiedades))

    def test_tools_list(self):
        respuesta = process(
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
            with self.subTest(herramienta=herramienta.name):
                self.assertNotIn("ANTHROPIC_API_KEY", herramienta.description)


if __name__ == "__main__":
    unittest.main()
