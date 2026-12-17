import contextlib
import importlib
import io
import os
import unittest
from unittest.mock import patch

main_module = importlib.import_module("pipeline_mcp.mcp.__main__")


class TestMain(unittest.TestCase):
    def test_version(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                main_module.main(["--version"])
        self.assertIn(cm.exception.code, (0, None))
        self.assertEqual(buf.getvalue().strip(), "pipeline-mcp 0.1.0")

    def test_help_in_english(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                main_module.main(["--help"])
        self.assertIn(cm.exception.code, (0, None))
        output = buf.getvalue()
        self.assertIn("PIPELINE_ORCHESTRATOR", output)
        self.assertIn("MCP", output)
        self.assertIn("bundled", output)
        self.assertIn("claude mcp add pipeline -s user -- pipeline-mcp", output)

    def test_orchestrator_sets_variable(self):
        with patch.dict(os.environ, {}, clear=False), patch.object(
            main_module, "serve"
        ) as fake_serve, patch.object(
            main_module.sys, "stdin", io.StringIO()
        ), patch.object(main_module.sys, "stdout", io.StringIO()):
            main_module.main(["--orchestrator", "/path/orq.py"])
            self.assertEqual(
                os.environ["PIPELINE_ORCHESTRATOR"], "/path/orq.py"
            )
        fake_serve.assert_called_once()

    def test_without_arguments_calls_serve(self):
        fake_stdin = io.StringIO()
        fake_stdout = io.StringIO()
        with patch.dict(os.environ, {}, clear=False), patch.object(
            main_module, "serve"
        ) as fake_serve, patch.object(
            main_module.sys, "stdin", fake_stdin
        ), patch.object(main_module.sys, "stdout", fake_stdout):
            main_module.main([])
        fake_serve.assert_called_once()
        args = fake_serve.call_args.args
        self.assertIs(args[0], fake_stdin)
        self.assertIs(args[1], fake_stdout)
        self.assertIsInstance(args[2], list)
        self.assertEqual(len(args[2]), 15)


if __name__ == "__main__":
    unittest.main()
