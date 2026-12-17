import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAKE = str(ROOT / "tests" / "fake_orchestrator.py")

EXECUTOR_DEEPSEEK = {
    "provider": "openai_compat",
    "model": "deepseek-v4-flash",
    "base_url": "https://api.deepseek.com",
    "key_env": "DEEPSEEK_API_KEY",
}

_NOT_FOUND = object()


def _find(data, key):
    if isinstance(data, dict):
        if key in data:
            return data[key]
        for value in data.values():
            found = _find(value, key)
            if found is not _NOT_FOUND:
                return found
    elif isinstance(data, list):
        for value in data:
            found = _find(value, key)
            if found is not _NOT_FOUND:
                return found
    return _NOT_FOUND


class MCPClient:
    def __init__(self):
        env = dict(
            os.environ,
            PYTHONUTF8="1",
            PYTHONIOENCODING="utf-8",
            PIPELINE_ORCHESTRATOR=FAKE,
        )
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "pipeline_mcp.mcp"],
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=env,
        )
        self.queue = queue.Queue()
        self.lines = []
        self._id = 0
        self._closed = False
        self._code = None
        self._elapsed = None
        self._stdout_thread = threading.Thread(
            target=self._read_stdout, daemon=True
        )
        self._stdout_thread.start()
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr, daemon=True
        )
        self._stderr_thread.start()

    def _read_stdout(self):
        try:
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    break
                self.lines.append(line)
                self.queue.put(line)
        except Exception:
            pass

    def _drain_stderr(self):
        try:
            while True:
                line = self.proc.stderr.readline()
                if not line:
                    break
        except Exception:
            pass

    def send_line(self, text):
        self.proc.stdin.write(text + "\n")
        self.proc.stdin.flush()

    def request(self, method, params=None):
        self._id += 1
        ident = self._id
        message = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            message["params"] = params
        self.send_line(json.dumps(message))
        line = self.queue.get(timeout=30)
        data = json.loads(line)
        if data.get("id") != ident:
            raise AssertionError(
                f"unexpected id in response: {data.get('id')!r} != {ident}"
            )
        return data

    def notify(self, method):
        message = {"jsonrpc": "2.0", "method": method}
        self.send_line(json.dumps(message))

    def call(self, name, arguments):
        response = self.request(
            "tools/call", {"name": name, "arguments": arguments}
        )
        result = response.get("result", {})
        is_error = bool(result.get("isError", False))
        content = result.get("content") or []
        text = content[0].get("text", "") if content else ""
        if is_error:
            return text, True
        try:
            return json.loads(text), False
        except (json.JSONDecodeError, TypeError):
            return text, False

    def close(self):
        if self._closed:
            return self._code, self._elapsed
        self._closed = True
        start = time.monotonic()
        try:
            if self.proc.stdin is not None:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        end = time.monotonic()
        self._code = self.proc.returncode
        self._elapsed = end - start
        self._stdout_thread.join(timeout=5)
        self._stderr_thread.join(timeout=5)
        return self._code, self._elapsed


class TestMCPE2E(unittest.TestCase):
    def test_full_session(self):
        tempdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tempdir.cleanup)
        repo = Path(tempdir.name)

        for command in (
            ["git", "init", "-q"],
            ["git", "config", "user.email", "test@example.com"],
            ["git", "config", "user.name", "Test"],
            ["git", "config", "core.autocrlf", "false"],
        ):
            subprocess.run(
                command,
                cwd=str(repo),
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        (repo / "tests").mkdir()
        (repo / "tests" / "test_x.py").write_text(
            "def test_ok():\n    assert True\n", encoding="utf-8"
        )

        client = MCPClient()
        self.addCleanup(client.close)

        # (1) initialize
        init = client.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        )
        self.assertEqual(init["result"]["serverInfo"]["name"], "pipeline")
        self.assertEqual(init["result"]["capabilities"].get("tools"), {})
        self.assertIn("request_key", init["result"].get("instructions", ""))
        self.assertIn(
            "PIPELINE_ANTHROPIC_KEY", init["result"]["instructions"]
        )

        # (2) initialized + ping
        client.notify("notifications/initialized")
        ping = client.request("ping")
        self.assertEqual(ping["result"], {})

        # (3) tools/list
        tools = client.request("tools/list")["result"]["tools"]
        self.assertEqual(len(tools), 15)
        names = {h["name"] for h in tools}
        self.assertIn("plan", names)
        self.assertIn("request_key", names)

        # (4) invalid JSON
        client.send_line("{broken")
        error_line = client.queue.get(timeout=30)
        error_data = json.loads(error_line)
        self.assertIsNone(error_data.get("id"))
        self.assertEqual(error_data["error"]["code"], -32700)

        # (5) unknown method
        unknown = client.request("no/such")
        self.assertEqual(unknown["error"]["code"], -32601)

        # (6) unknown tool
        _, is_error = client.call("does_not_exist", {})
        self.assertTrue(is_error)

        # (7) detect_tests without repo
        _, is_error = client.call("detect_tests", {})
        self.assertTrue(is_error)

        # (8) requirements and initial commit
        requirements, is_error = client.call(
            "check_requirements", {"repo": str(repo)}
        )
        self.assertFalse(is_error, requirements)
        self.assertIs(_find(requirements, "all_ok"), False)

        commit, is_error = client.call(
            "create_initial_commit", {"repo": str(repo)}
        )
        if is_error:
            commit, is_error = client.call(
                "create_initial_commit",
                {"repo": str(repo), "message": "Initial"},
            )
        self.assertFalse(is_error, commit)
        self.assertIs(_find(commit, "created"), True)

        requirements, is_error = client.call(
            "check_requirements", {"repo": str(repo)}
        )
        self.assertFalse(is_error, requirements)
        self.assertIs(_find(requirements, "all_ok"), True)

        # (9) detect_tests with repo
        tests, is_error = client.call(
            "detect_tests", {"repo": str(repo)}
        )
        self.assertFalse(is_error, tests)
        self.assertIs(_find(tests, "found"), True)

        # (10) write config
        config, is_error = client.call(
            "write_config",
            {
                "repo": str(repo),
                "planner": {"provider": "claude_cli", "model": "opus"},
                "executor": EXECUTOR_DEEPSEEK,
            },
        )
        self.assertFalse(is_error, config)
        written = _find(config, "written")
        self.assertIsInstance(written, list, config)
        paths = [
            e if isinstance(e, str) else json.dumps(e, ensure_ascii=False)
            for e in written
        ]
        self.assertTrue(
            any("pipeline.json" in p.replace("\\", "/") for p in paths),
            config,
        )
        self.assertTrue(list(repo.rglob("pipeline.json")))

        # (11) prepare_env
        env, is_error = client.call(
            "prepare_env", {"repo": str(repo)}
        )
        self.assertFalse(is_error, env)
        self.assertIs(_find(env, "env_ignored"), True)

        # (12) keys_status
        keys, is_error = client.call(
            "keys_status", {"repo": str(repo)}
        )
        if is_error or "DEEPSEEK_API_KEY" not in json.dumps(
            keys, ensure_ascii=False
        ):
            keys2, is_error2 = client.call("keys_status", {})
            if not is_error2:
                keys, is_error = keys2, is_error2
        self.assertFalse(is_error, keys)
        self.assertIn(
            "DEEPSEEK_API_KEY", json.dumps(keys, ensure_ascii=False)
        )

        # (13) plan and wait on process_status
        start = time.monotonic()
        plan, is_error = client.call(
            "plan", {"repo": str(repo), "request": "test"}
        )
        self.assertFalse(is_error, plan)
        process = _find(plan, "process")
        if process is _NOT_FOUND:
            process = plan

        status = None
        while time.monotonic() - start < 30:
            current_status, is_error = client.call(
                "process_status", {"process": process}
            )
            if is_error:
                self.fail(f"process_status failed: {current_status!r}")
            if _find(current_status, "finished") is True:
                status = current_status
                break
            time.sleep(0.2)
        self.assertIsNotNone(status, "process_status did not finish in 30 s")
        self.assertEqual(_find(status, "exit_code"), 0)

        run_id = _find(status, "run_id")
        if run_id is _NOT_FOUND:
            run_id = _find(plan, "run_id")

        # (14) read_plan
        read_plan = None
        plan_error = None
        for arguments in (
            {"repo": str(repo)},
            {"repo": str(repo), "run_id": "20261231-120000"},
            {"process": process},
            {"repo": str(repo), "process": process},
        ):
            read_plan, plan_error = client.call(
                "read_plan", arguments
            )
            if not plan_error:
                plan_text = (
                    read_plan
                    if isinstance(read_plan, str)
                    else json.dumps(read_plan, ensure_ascii=False)
                )
                if "Primera issue" in plan_text:
                    break
        self.assertFalse(plan_error, read_plan)
        plan_text = (
            read_plan
            if isinstance(read_plan, str)
            else json.dumps(read_plan, ensure_ascii=False)
        )
        self.assertIn("Primera issue", plan_text)

        if run_id is _NOT_FOUND:
            run_id = _find(read_plan, "run_id")
        self.assertEqual(run_id, "20261231-120000")

        # (15) close
        code, elapsed = client.close()
        self.assertEqual(code, 0)
        self.assertLess(elapsed, 10)

        # All lines received on stdout must be valid JSON-RPC
        self.assertTrue(client.lines)
        for line in client.lines:
            data = json.loads(line)
            self.assertEqual(data.get("jsonrpc"), "2.0")


if __name__ == "__main__":
    unittest.main()
