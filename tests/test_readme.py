import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestReadme(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_contains_tools(self):
        from pipeline_mcp.mcp.tools import all_tools

        for tool in all_tools():
            with self.subTest(tool=tool.name):
                self.assertIn(tool.name, self.text)

    def test_contains_order_and_variable(self):
        self.assertIn("pipeline-mcp", self.text)
        self.assertIn("PIPELINE_ORCHESTRATOR", self.text)

    def test_anthropic_api_key_only_to_advise_against(self):
        lines = [l for l in self.text.splitlines() if "ANTHROPIC_API_KEY" in l]
        self.assertLessEqual(len(lines), 1)
        for line in lines:
            self.assertIn("never", line.lower())
        self.assertLessEqual(self.text.count("ANTHROPIC_API_KEY"), 1)

    def test_repository_url(self):
        self.assertIn("https://github.com/miquelmq04/pipeline-mcp", self.text)
        self.assertNotIn("<URL-del-repositorio>", self.text)


if __name__ == "__main__":
    unittest.main()
