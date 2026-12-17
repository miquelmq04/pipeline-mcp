import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.mcp.common import (
    BUNDLED_ORCHESTRATOR,
    ORCHESTRATOR_PROPERTY,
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
            # Without anything, the bundled copy is used.
            result = resolve_orchestrator(
                {},
                env={},
                settings_path=str(base / "missing.json"),
            )
            self.assertEqual(result, str(Path(BUNDLED_ORCHESTRATOR).resolve()))
            self.assertTrue(Path(result).is_file())
            self.assertEqual(Path(result).name, "orquestrador.py")
            # A non-existent path is rejected.
            with self.assertRaises(ToolError) as ctx:
                resolve_orchestrator(
                    {"orchestrator": str(base / "does-not-exist.py")},
                    env={},
                    settings_path=settings,
                )
            self.assertIn("not found", str(ctx.exception))

    def test_missing_explicit_paths_do_not_fall_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            missing = base / "nope.py"
            settings = base / "settings.json"
            settings.write_text(
                json.dumps({"orchestrator_path": str(missing)}), encoding="utf-8"
            )
            cases = [
                (
                    {},
                    {ORCHESTRATOR_VARIABLE: str(missing)},
                    str(base / "missing.json"),
                ),
                ({}, {}, str(settings)),
                ({"orchestrator": str(missing)}, {}, str(base / "missing.json")),
            ]
            for arguments, env, settings_path in cases:
                with self.assertRaises(ToolError) as ctx:
                    resolve_orchestrator(
                        arguments, env=env, settings_path=settings_path
                    )
                self.assertIn("not found", str(ctx.exception))

    def test_missing_bundled_copy_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "pipeline_mcp.mcp.common.BUNDLED_ORCHESTRATOR",
                str(Path(tmp) / "absent.py"),
            ):
                with self.assertRaises(ToolError) as ctx:
                    resolve_orchestrator(
                        {},
                        env={},
                        settings_path=str(Path(tmp) / "missing.json"),
                    )
            self.assertIn("PIPELINE_ORCHESTRATOR", str(ctx.exception))

    def test_orchestrator_property_mentions_bundled(self):
        description = ORCHESTRATOR_PROPERTY["description"]
        self.assertIn("bundled", description)
        self.assertIn("PIPELINE_ORCHESTRATOR", description)

    def test_schema(self):
        result = schema({"repo": REPO_PROPERTY}, ["repo"])
        self.assertEqual(result["type"], "object")
        self.assertEqual(result["required"], ["repo"])
        self.assertEqual(result["properties"], {"repo": REPO_PROPERTY})


if __name__ == "__main__":
    unittest.main()
