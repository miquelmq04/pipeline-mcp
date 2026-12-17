import unittest


class PaqueteTest(unittest.TestCase):
    def test_importa_paquetes(self):
        import pipeline_mcp
        import pipeline_mcp.logica

        self.assertIsNotNone(pipeline_mcp.logica)


if __name__ == "__main__":
    unittest.main()
