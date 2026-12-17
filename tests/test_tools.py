import unittest

from pipeline_mcp.mcp.tools import NAMES, all_tools
from pipeline_mcp.mcp.protocol import process


class TestTools(unittest.TestCase):
    def test_expected_names(self):
        tools = all_tools()
        self.assertEqual({t.name for t in tools}, set(NAMES))
        self.assertEqual(len(tools), 15)

    def test_schemas_and_descriptions(self):
        for tool in all_tools():
            with self.subTest(tool=tool.name):
                self.assertTrue(tool.description)
                self.assertGreaterEqual(len(tool.description), 40)
                self.assertEqual(tool.input_schema["type"], "object")
                self.assertIsInstance(tool.input_schema["properties"], dict)
                for required in tool.input_schema["required"]:
                    self.assertIn(required, tool.input_schema["properties"])
                self.assertTrue(callable(tool.handler))

    def test_forbidden_sensitive_properties(self):
        forbidden = {
            "valor",
            "clave",
            "key",
            "api_key",
            "secreto",
            "value",
            "secret",
        }
        for tool in all_tools():
            with self.subTest(tool=tool.name):
                properties = tool.input_schema.get("properties", {})
                self.assertTrue(forbidden.isdisjoint(properties))

    def test_tools_list(self):
        response = process(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            all_tools(),
        )
        self.assertNotIn("error", response)
        result = response["result"]
        tools = result["tools"] if isinstance(result, dict) else result
        self.assertEqual(len(tools), 15)
        for tool in tools:
            self.assertIn("name", tool)
            self.assertIn("description", tool)
            self.assertIn("inputSchema", tool)

    def test_descriptions_without_anthropic_api_key(self):
        for tool in all_tools():
            with self.subTest(tool=tool.name):
                self.assertNotIn("ANTHROPIC_API_KEY", tool.description)


if __name__ == "__main__":
    unittest.main()
