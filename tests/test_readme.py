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

    def test_how_it_works_diagram(self):
        self.assertIn("```mermaid", self.text)
        self.assertIn("## How it works", self.text)
        self.assertIn("## Requirements", self.text)
        self.assertLess(
            self.text.index("## How it works"), self.text.index("## Requirements")
        )
        self.assertLess(
            self.text.index("## What it is"), self.text.index("## How it works")
        )
        start = self.text.index("```mermaid") + len("```mermaid")
        end = self.text.index("```", start)
        block = self.text[start:end]
        for word in ("Planner", "Executor", "ia/"):
            with self.subTest(word=word):
                self.assertIn(word, block)

    def test_bundled_orchestrator(self):
        self.assertNotIn("must be downloaded separately", self.text)
        self.assertIn("is bundled with the package", self.text)
        self.assertIn("claude mcp add pipeline -s user -- pipeline-mcp", self.text)
        self.assertIn("claude mcp add pipeline -s user '--' pipeline-mcp", self.text)
        self.assertIn("Catalan", self.text)
        self.assertIn("## Registering it in your agent", self.text)
        section = self.text[
            self.text.index("## Registering it in your agent") : self.text.index(
                "### Using another copy"
            )
        ]
        self.assertNotIn("PIPELINE_ORCHESTRATOR", section)

    def test_mentions_workflow_instructions(self):
        section = self.text[
            self.text.index("## How it works") : self.text.index("## Requirements")
        ]
        self.assertIn("workflow instructions", section)
        self.assertIn("no extra skill is needed", section)


if __name__ == "__main__":
    unittest.main()
