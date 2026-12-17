import re
import unittest

from pipeline_mcp.mcp.instructions import INSTRUCTIONS
from pipeline_mcp.mcp.tools import NAMES

NON_TOOL_IDENTIFIERS = {
    "claude_cli",
    "openai_compat",
    "base_url",
    "run_id",
    "max_attempts",
    "max_tokens",
}

TOOL_LIKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")


class TestInstructions(unittest.TestCase):
    def test_is_non_empty_string(self):
        self.assertIsInstance(INSTRUCTIONS, str)
        self.assertEqual(INSTRUCTIONS, INSTRUCTIONS.strip())
        self.assertTrue(
            INSTRUCTIONS.startswith("pipeline-mcp runs a two-model pipeline")
        )

    def test_every_tool_is_mentioned(self):
        for name in NAMES:
            with self.subTest(tool=name):
                self.assertRegex(INSTRUCTIONS, r"\b" + re.escape(name) + r"\b")

    def test_every_tool_like_word_is_a_tool(self):
        words = set(TOOL_LIKE.findall(INSTRUCTIONS))
        unknown = words - set(NAMES) - NON_TOOL_IDENTIFIERS
        self.assertEqual(unknown, set())
        self.assertTrue(NON_TOOL_IDENTIFIERS.isdisjoint(NAMES))

    def test_key_rules(self):
        for text in (
            "PIPELINE_ANTHROPIC_KEY",
            "request_key",
            "Never suggest ANTHROPIC_API_KEY",
            "never push",
        ):
            with self.subTest(text=text):
                self.assertIn(text, INSTRUCTIONS)

    def test_anthropic_api_key_only_forbidden(self):
        sentences = re.split(r"(?<=[.!?])\s+", INSTRUCTIONS)
        matching = [
            sentence
            for sentence in sentences
            if "ANTHROPIC_API_KEY" in sentence.replace("PIPELINE_ANTHROPIC_KEY", "")
        ]
        self.assertTrue(matching)
        for sentence in matching:
            self.assertIn("never", sentence.lower())

    def test_ascii_lines_and_structure(self):
        self.assertIn("Setting up a repository (in this order):", INSTRUCTIONS)
        self.assertIn("Implementing a feature:", INSTRUCTIONS)
        self.assertIn("\nRules: ", INSTRUCTIONS)


if __name__ == "__main__":
    unittest.main()
