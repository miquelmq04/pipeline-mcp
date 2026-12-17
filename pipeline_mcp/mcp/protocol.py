"""JSON-RPC 2.0 over stdio for the pipeline MCP server."""

import json
import sys
from dataclasses import dataclass, field
from typing import Callable, TextIO

from pipeline_mcp import __version__
from pipeline_mcp.mcp.instructions import INSTRUCTIONS

PROTOCOL_VERSION = "2025-06-18"
SERVER_NAME = "pipeline"
SERVER_VERSION = __version__


class ToolError(Exception):
    """Expected tool error; its message is returned to the agent as is."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict
    handler: Callable[[dict], dict]


def _response(id_, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _error(id_, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _tool_result(text: str, is_error: bool = False) -> dict:
    result = {"content": [{"type": "text", "text": text}]}
    if is_error:
        result["isError"] = True
    return result


def call_tool(params: dict, tools: list[Tool]) -> dict:
    name = params.get("name")
    if not isinstance(name, str) or not name:
        return _tool_result("Missing tool name.", True)

    tool = next((t for t in tools if t.name == name), None)
    if tool is None:
        return _tool_result(f"Unknown tool: {name}", True)

    arguments = params.get("arguments") or {}
    if not isinstance(arguments, dict):
        return _tool_result("Arguments must be a JSON object.", True)

    missing = [
        required
        for required in tool.input_schema.get("required", [])
        if arguments.get(required) is None
    ]
    if missing:
        return _tool_result("Missing arguments: " + ", ".join(missing), True)

    try:
        result = tool.handler(arguments)
    except ToolError as e:
        return _tool_result(str(e), True)
    except Exception as e:
        print(f"Error in {name}: {type(e).__name__}: {e}", file=sys.stderr)
        return _tool_result(f"Unexpected error in {name}: {e}", True)

    return _tool_result(json.dumps(result, ensure_ascii=False))


def process(message, tools: list[Tool]) -> dict | None:
    if isinstance(message, str):
        try:
            message = json.loads(message)
        except ValueError:
            return _error(None, -32700, "Invalid JSON.")

    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        if isinstance(message, dict) and "id" not in message:
            return None
        id_ = message.get("id") if isinstance(message, dict) else None
        return _error(id_, -32600, "Invalid request.")

    if "id" not in message:
        return None

    id_ = message.get("id")
    method = message["method"]
    params = message.get("params") or {}
    if not isinstance(params, dict):
        params = {}

    if method == "initialize":
        return _response(
            id_,
            {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": INSTRUCTIONS,
            },
        )
    if method == "ping":
        return _response(id_, {})
    if method == "tools/list":
        return _response(
            id_,
            {
                "tools": [
                    {
                        "name": t.name,
                        "description": t.description,
                        "inputSchema": t.input_schema,
                    }
                    for t in tools
                ]
            },
        )
    if method == "tools/call":
        return _response(id_, call_tool(params, tools))
    return _error(id_, -32601, f"Unknown method: {method}")


def serve(input_stream: TextIO, output_stream: TextIO, tools: list[Tool]) -> None:
    for line in input_stream:
        line = line.strip()
        if not line:
            continue
        response = process(line, tools)
        if response is not None:
            output_stream.write(json.dumps(response, ensure_ascii=False) + "\n")
            output_stream.flush()
