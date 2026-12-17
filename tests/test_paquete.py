import unittest


class PaqueteTest(unittest.TestCase):
    def test_importa_paquetes(self):
        import pipeline_mcp
        import pipeline_mcp.logica

        self.assertIsNotNone(pipeline_mcp.logica)

    def test_version_definida(self):
        import pipeline_mcp

        self.assertEqual(pipeline_mcp.__version__, "0.1.0")

    def test_protocolo_usa_version_del_paquete(self):
        import pipeline_mcp
        from pipeline_mcp.mcp.protocolo import VERSION_SERVIDOR

        self.assertEqual(VERSION_SERVIDOR, pipeline_mcp.__version__)


if __name__ == "__main__":
    unittest.main()
