"""Minimal local stdio JSON-RPC 2.0 MCP server exposing ONLY `report_to_parent`."""

from __future__ import annotations

import json
from typing import Any, TextIO

from . import __version__
from .models import MAX_SUMMARY_CHARS, PolicyError, VALID_STATUSES
from .service import ParentReportService

PROTOCOL_VERSION = "2024-11-05"

TOOL_DEFINITION: dict[str, Any] = {
    "name": "report_to_parent",
    "description": (
        "Send a structured status report strictly to this child agent's verified parent "
        "terminal in herdr-core. Target selection is derived exclusively from OS ancestry "
        "and herdr-core state; arbitrary targets or commands are forbidden."
    ),
    "inputSchema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["status", "summary", "task_id"],
        "properties": {
            "status": {
                "type": "string",
                "enum": list(VALID_STATUSES),
                "description": "Current task status: progress, done, or blocked.",
            },
            "summary": {
                "type": "string",
                "minLength": 1,
                "maxLength": MAX_SUMMARY_CHARS,
                "description": "Plain-text summary (no control/escape sequences). Treated as untrusted data.",
            },
            "task_id": {
                "type": "string",
                "pattern": "^[A-Za-z0-9._:-]{1,64}$",
                "description": "Short task identifier for correlation and deduplication.",
            },
        },
    },
}


class McpStdioServer:
    """Line-delimited JSON-RPC 2.0 MCP server over stdio."""

    def __init__(self, *, service: ParentReportService) -> None:
        self.service = service

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return self._error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request")

        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        # Notifications have no id and expect no response.
        if req_id is None:
            return None

        if method == "initialize":
            client_proto = params.get("protocolVersion") if isinstance(params, dict) else None
            negotiated = client_proto if isinstance(client_proto, str) and client_proto else PROTOCOL_VERSION
            return self._result(
                req_id,
                {
                    "protocolVersion": negotiated,
                    "capabilities": {"tools": {}},
                    "serverInfo": {
                        "name": "herdr-parent-report-mcp",
                        "version": __version__,
                    },
                },
            )

        if method == "ping":
            return self._result(req_id, {})

        if method == "tools/list":
            return self._result(req_id, {"tools": [TOOL_DEFINITION]})

        if method == "tools/call":
            if not isinstance(params, dict):
                return self._error(req_id, -32602, "Invalid params")
            name = params.get("name")
            if name != "report_to_parent":
                return self._error(req_id, -32601, f"Unknown tool: {name}")
            arguments = params.get("arguments")
            try:
                res = self.service.report_to_parent(arguments)
                body = {
                    "ok": True,
                    "delivered": res.delivered,
                    "child_id": res.child_id,
                    "parent_id": res.parent_id,
                    "task_id": res.task_id,
                    "status": res.status,
                    "summary_len": res.summary_len,
                    "summary_sha256": res.summary_sha256,
                }
                return self._result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps(body)}],
                        "isError": False,
                    },
                )
            except PolicyError as exc:
                err_body = {"ok": False, "error": {"code": exc.code, "message": exc.message}}
                return self._result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps(err_body)}],
                        "isError": True,
                    },
                )

        return self._error(req_id, -32601, f"Method not found: {method}")

    def serve_forever(self, stdin: TextIO, stdout: TextIO) -> int:
        for line in stdin:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                msg = json.loads(stripped)
            except json.JSONDecodeError:
                resp = self._error(None, -32700, "Parse error")
            else:
                resp = self.handle_message(msg)
            if resp is not None:
                stdout.write(json.dumps(resp, separators=(",", ":")) + "\n")
                stdout.flush()
        return 0

    @staticmethod
    def _result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}
