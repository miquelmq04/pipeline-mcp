import unittest


class PackageTest(unittest.TestCase):
    def test_imports_packages(self):
        import pipeline_mcp
        import pipeline_mcp.core

        self.assertIsNotNone(pipeline_mcp.core)

    def test_version_defined(self):
        import pipeline_mcp

        self.assertEqual(pipeline_mcp.__version__, "0.1.0")

    def test_protocol_uses_package_version(self):
        import pipeline_mcp
        from pipeline_mcp.mcp.protocol import SERVER_VERSION

        self.assertEqual(SERVER_VERSION, pipeline_mcp.__version__)


if __name__ == "__main__":
    unittest.main()
