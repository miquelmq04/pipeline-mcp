import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline_mcp.mcp import tools_runs as hp
from pipeline_mcp.mcp.protocol import ToolError

FAKE = str(Path(__file__).resolve().parent / "fake_orchestrator.py")


class TestProcessTools(unittest.TestCase):
    def _wait(self, id_, seconds=20):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            status = hp.tool_process_status(
                {"process": id_, "lines": 500}
            )
            if status["finished"]:
                return status
            time.sleep(0.1)
        self.fail(f"Process {id_} did not finish within {seconds} seconds.")

    def _plan(self, tmp):
        launched = hp.tool_plan(
            {
                "repo": tmp,
                "request": "do something",
                "orchestrator": FAKE,
            }
        )
        status = self._wait(launched["process"])
        self.assertEqual(status["exit_code"], 0)
        self.assertEqual(status["run_id"], "20261231-120000")
        return launched, status

    def test_plan_and_read_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            launched, status = self._plan(tmp)

            self.assertIn("Pla guardat", "\n".join(status["last_lines"]))
            log = Path(launched["log"])
            self.assertTrue(log.is_file())
            self.assertEqual(
                log.parent,
                Path(tmp) / ".pipeline" / "_processes",
            )

            plan = hp.tool_read_plan(
                {"repo": tmp, "run_id": "20261231-120000"}
            )
            self.assertIn("Primera issue", plan["plan"])

            with self.assertRaises(ToolError):
                hp.tool_read_report(
                    {"repo": tmp, "run_id": "20261231-120000"}
                )

    def test_execute_report_and_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._plan(tmp)

            launched = hp.tool_execute(
                {
                    "repo": tmp,
                    "run_id": "20261231-120000",
                    "orchestrator": FAKE,
                }
            )
            status = self._wait(launched["process"])
            self.assertEqual(status["exit_code"], 0)
            self.assertEqual(status["run_id"], "20261231-120000")

            report = hp.tool_read_report(
                {"repo": tmp, "run_id": "20261231-120000"}
            )
            self.assertIn("Informe", report["report"])

            runs = hp.tool_list_runs({"repo": tmp})["runs"]
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["run_id"], "20261231-120000")
            self.assertEqual(runs[0]["done"], 1)
            self.assertNotIn(
                "_processes",
                [e["run_id"] for e in runs],
            )

    def test_execute_nonexistent_or_invalid_run_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ToolError):
                hp.tool_execute(
                    {
                        "repo": tmp,
                        "run_id": "20260101-000000",
                        "orchestrator": FAKE,
                    }
                )
            with self.assertRaises(ToolError):
                hp.tool_execute(
                    {
                        "repo": tmp,
                        "run_id": "../x",
                        "orchestrator": FAKE,
                    }
                )

    def test_unknown_process_status(self):
        with self.assertRaises(ToolError):
            hp.tool_process_status(
                {"process": "process-that-does-not-exist-123"}
            )

    def test_plan_uses_environment_variable(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"PIPELINE_ORCHESTRATOR": FAKE}):
                launched = hp.tool_plan(
                    {"repo": tmp, "request": "do something"}
                )
                status = self._wait(launched["process"])
                self.assertEqual(status["exit_code"], 0)
                self.assertEqual(status["run_id"], "20261231-120000")

    def test_diagnose(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "pipeline_mcp.mcp.tools_runs.run_doctor",
                return_value=(0, "everything ok"),
            ):
                result = hp.tool_diagnose(
                    {"repo": tmp, "orchestrator": FAKE}
                )
                self.assertEqual(
                    result,
                    {
                        "exit_code": 0,
                        "ok": True,
                        "output": "everything ok",
                    },
                )

            with patch(
                "pipeline_mcp.mcp.tools_runs.run_doctor",
                return_value=(
                    None,
                    "Cannot find orquestrador.py in: x",
                ),
            ):
                with self.assertRaises(ToolError):
                    hp.tool_diagnose(
                        {"repo": tmp, "orchestrator": FAKE}
                    )

    def test_plan_does_not_add_yes_or_pr(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "pipeline_mcp.mcp.tools_runs.subprocess.Popen"
            ) as popen:
                hp.tool_plan(
                    {
                        "repo": tmp,
                        "request": "do something",
                        "orchestrator": FAKE,
                    }
                )
                self.assertTrue(popen.called)
                args, kwargs = popen.call_args
                command = args[0]
                self.assertIn("--plan-only", command)
                self.assertNotIn("--yes", command)
                self.assertNotIn("--pr", command)
                self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
                self.assertIn("stdout", kwargs)


if __name__ == "__main__":
    unittest.main()
