import json
import tempfile
import unittest
from pathlib import Path

from pipeline_mcp.mcp.common import (
    ORCHESTRATOR_VARIABLE,
    REPO_PROPERTY,
    repo_path,
    resolve_orchestrator,
    schema,
)
from pipeline_mcp.mcp.protocol import ToolError


class TestCommon(unittest.TestCase):
    def test_repo_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ToolError):
                repo_path({})
            with self.assertRaises(ToolError):
                repo_path({"repo": ""})
            with self.assertRaises(ToolError):
                repo_path({"repo": str(Path(tmp) / "does-not-exist")})
            self.assertEqual(repo_path({"repo": tmp}), str(Path(tmp).resolve()))

    def test_resolve_orchestrator(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            a = base / "a.py"
            a.write_text("", encoding="utf-8")
            b = base / "b.py"
            b.write_text("", encoding="utf-8")
            c = base / "c.py"
            c.write_text("", encoding="utf-8")
            settings = base / "settings.json"
            settings.write_text(
                json.dumps({"orchestrator_path": str(c)}), encoding="utf-8"
            )

            # The argument takes priority over the environment.
            self.assertEqual(
                resolve_orchestrator(
                    {"orchestrator": str(a)},
                    env={ORCHESTRATOR_VARIABLE: str(b)},
                    settings_path=settings,
                ),
                str(a.resolve()),
            )
            # The environment takes priority over the settings.
            self.assertEqual(
                resolve_orchestrator(
                    {},
                    env={ORCHESTRATOR_VARIABLE: str(b)},
                    settings_path=settings,
                ),
                str(b.resolve()),
            )
            # Without argument or environment, the settings are used.
            self.assertEqual(
                resolve_orchestrator({}, env={}, settings_path=settings),
                str(c.resolve()),
            )
            # Without anything, ToolError is raised mentioning the variable.
            with self.assertRaises(ToolError) as ctx:
                resolve_orchestrator(
                    {},
                    env={},
                    settings_path=str(base / "missing.json"),
                )
            self.assertIn("PIPELINE_ORCHESTRATOR", str(ctx.exception))
            # A non-existent path is rejected.
            with self.assertRaises(ToolError) as ctx:
                resolve_orchestrator(
                    {"orchestrator": str(base / "does-not-exist.py")},
                    env={},
                    settings_path=settings,
                )
            self.assertIn("not found", str(ctx.exception))

    def test_schema(self):
        result = schema({"repo": REPO_PROPERTY}, ["repo"])
        self.assertEqual(result["type"], "object")
        self.assertEqual(result["required"], ["repo"])
        self.assertEqual(result["properties"], {"repo": REPO_PROPERTY})


if __name__ == "__main__":
    unittest.main()
