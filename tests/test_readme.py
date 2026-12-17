import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


class TestReadme(unittest.TestCase):
    def setUp(self):
        self.texto = (RAIZ / "README.md").read_text(encoding="utf-8")

    def test_contiene_herramientas(self):
        from pipeline_mcp.mcp.herramientas import todas

        for h in todas():
            with self.subTest(herramienta=h.nombre):
                self.assertIn(h.nombre, self.texto)

    def test_contiene_orden_y_variable(self):
        self.assertIn("pipeline-mcp", self.texto)
        self.assertIn("PIPELINE_ORQUESTRADOR", self.texto)

    def test_anthropic_api_key_solo_para_desaconsejar(self):
        lineas = [l for l in self.texto.splitlines() if "ANTHROPIC_API_KEY" in l]
        self.assertLessEqual(len(lineas), 1)
        for l in lineas:
            self.assertIn("nunca", l.lower())
        self.assertLessEqual(self.texto.count("ANTHROPIC_API_KEY"), 1)


if __name__ == "__main__":
    unittest.main()
