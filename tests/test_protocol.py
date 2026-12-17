import contextlib
import io
import json
import unittest

from pipeline_mcp.mcp.instructions import INSTRUCTIONS
from pipeline_mcp.mcp.protocol import (
    PROTOCOL_VERSION,
    SERVER_NAME,
    SERVER_VERSION,
    Tool,
    ToolError,
    process,
    serve,
)


def _tools():
    def fails(_arguments):
        raise ToolError("Something went wrong")

    def crashes(_arguments):
        raise RuntimeError("x")

    return [
        Tool(
            "echo",
            "Returns the received text.",
            {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
            lambda a: {"echo": a["text"]},
        ),
        Tool("fails", "Raises an expected error.", {"type": "object"}, fails),
        Tool("crashes", "Raises an unexpected error.", {"type": "object"}, crashes),
    ]


class TestProtocol(unittest.TestCase):
    def setUp(self):
        self.tools = _tools()

    def _request(self, method, params=None, id_=1):
        message = {"jsonrpc": "2.0", "id": id_, "method": method}
        if params is not None:
            message["params"] = params
        return process(message, self.tools)

    def test_initialize_with_protocol_version(self):
        response = self._request("initialize", {"protocolVersion": "2024-11-05"})
        result = response["result"]
        self.assertEqual(result["protocolVersion"], "2024-11-05")
        self.assertEqual(
            result["serverInfo"],
            {"name": SERVER_NAME, "version": SERVER_VERSION},
        )
        self.assertEqual(result["capabilities"], {"tools": {}})
        self.assertEqual(result["instructions"], INSTRUCTIONS)

    def test_initialize_has_instructions(self):
        response = self._request("initialize")
        instructions = response["result"]["instructions"]
        self.assertIsInstance(instructions, str)
        self.assertIn("request_key", instructions)
        self.assertEqual(
            set(response["result"]),
            {"protocolVersion", "capabilities", "serverInfo", "instructions"},
        )

    def test_initialize_without_protocol_version(self):
        response = self._request("initialize")
        self.assertEqual(response["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(response["result"]["protocolVersion"], PROTOCOL_VERSION)

    def test_ping_with_zero_id(self):
        response = self._request("ping", id_=0)
        self.assertEqual(response["result"], {})
        self.assertEqual(response["id"], 0)

    def test_notification_returns_none(self):
        message = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        self.assertIsNone(process(message, self.tools))

    def test_unknown_method(self):
        response = self._request("unknown/method", id_=3)
        self.assertEqual(response["error"]["code"], -32601)
        self.assertEqual(response["id"], 3)

    def test_invalid_json(self):
        response = process("{broken", self.tools)
        self.assertEqual(response["error"]["code"], -32700)
        self.assertIsNone(response["id"])

    def test_tools_list(self):
        response = self._request("tools/list")
        tools = response["result"]["tools"]
        self.assertEqual(len(tools), 3)
        echo = tools[0]
        self.assertEqual(echo["name"], "echo")
        self.assertIn("description", echo)
        self.assertIn("inputSchema", echo)
        self.assertEqual(echo["inputSchema"]["required"], ["text"])

    def test_tools_call_echo(self):
        response = self._request(
            "tools/call", {"name": "echo", "arguments": {"text": "ñ"}}
        )
        result = response["result"]
        self.assertNotIn("isError", result)
        text = result["content"][0]["text"]
        self.assertEqual(json.loads(text), {"echo": "ñ"})

    def test_tools_call_unknown_tool(self):
        self._assert_tool_error({"name": "missing"})

    def test_tools_call_without_name(self):
        self._assert_tool_error({"arguments": {}})

    def test_tools_call_missing_argument(self):
        self._assert_tool_error({"name": "echo", "arguments": {}})

    def test_tools_call_expected_error(self):
        result = self._assert_tool_error({"name": "fails"})
        self.assertEqual(result["content"][0]["text"], "Something went wrong")

    def test_tools_call_unexpected_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            result = self._assert_tool_error({"name": "crashes"})
        self.assertEqual(
            result["content"][0]["text"], "Unexpected error in crashes: x"
        )

    def _assert_tool_error(self, params):
        response = self._request("tools/call", params)
        self.assertIn("result", response)
        self.assertNotIn("error", response)
        result = response["result"]
        self.assertTrue(result.get("isError"))
        return result

    def test_serve(self):
        input_lines = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            "",
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
        ]
        input_stream = io.StringIO("\n".join(input_lines) + "\n")
        output_stream = io.StringIO()

        serve(input_stream, output_stream, self.tools)

        output_lines = output_stream.getvalue().splitlines()
        self.assertEqual(len(output_lines), 2)
        responses = [json.loads(line) for line in output_lines]
        self.assertEqual(responses[0]["id"], 1)
        self.assertEqual(responses[1]["id"], 2)
        self.assertEqual(responses[1]["result"], {})

    def test_process_invalid_request(self):
        response = process({"jsonrpc": "2.0", "id": 7}, self.tools)
        self.assertEqual(response["error"]["code"], -32600)
        self.assertEqual(response["id"], 7)


if __name__ == "__main__":
    unittest.main()
