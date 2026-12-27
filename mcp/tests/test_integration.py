"""Integration tests over MCP stdio JSON-RPC 2.0 covering all 10 required scenarios."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from herdr_parent_report_mcp.audit import AuditLogger
from herdr_parent_report_mcp.guard import ReportGuard
from herdr_parent_report_mcp.identity import HerdrIdentityVerifier
from herdr_parent_report_mcp.mcp_server import McpStdioServer
from herdr_parent_report_mcp.models import TerminalRecord
from herdr_parent_report_mcp.service import ParentReportService
from tests.fakes import FakeAncestry, FakeClock, FakeHerdrClient


def _build_server(
    *,
    terminals: dict[str, TerminalRecord],
    ancestry_pids: list[int],
    env: dict[str, str],
    available: bool = True,
    send_fails_unavailable: bool = False,
    max_reports: int = 5,
    audit_path: Path | None = None,
) -> tuple[McpStdioServer, FakeHerdrClient, AuditLogger, FakeClock]:
    clock = FakeClock()
    client = FakeHerdrClient(
        terminals,
        available=available,
        send_fails_unavailable=send_fails_unavailable,
    )
    verifier = HerdrIdentityVerifier(client=client, ancestry=FakeAncestry(ancestry_pids), env=env)
    guard = ReportGuard(max_reports=max_reports, rate_window_s=60.0, dedup_window_s=120.0, clock=clock)
    audit = AuditLogger(audit_path)
    service = ParentReportService(client=client, verifier=verifier, guard=guard, audit=audit)
    return McpStdioServer(service=service), client, audit, clock


def _rpc(server: McpStdioServer, payload: dict) -> dict:
    stdin = io.StringIO(json.dumps(payload) + "\n")
    stdout = io.StringIO()
    server.serve_forever(stdin, stdout)
    return json.loads(stdout.getvalue().strip())


def _call_report(server: McpStdioServer, arguments: dict, req_id: int = 1) -> tuple[bool, dict]:
    resp = _rpc(
        server,
        {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": "report_to_parent", "arguments": arguments},
        },
    )
    result = resp["result"]
    body = json.loads(result["content"][0]["text"])
    return bool(result["isError"]), body


class TestMcpIntegrationAll10Scenarios(unittest.TestCase):
    def _base_terminals(self, *, parent_state: str = "live", parent_status: str = "working") -> dict[str, TerminalRecord]:
        return {
            "t2": TerminalRecord("t2", parent_state, parent_status, None, 1000, 1001, name="leader"),
            "t3": TerminalRecord("t3", "live", "working", "t2", 2000, 2001, name="reviewer"),
        }

    def test_protocol_exposes_only_single_tool(self) -> None:
        server, _, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
        )
        init_resp = _rpc(server, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "herdr-parent-report-mcp")

        tools_resp = _rpc(server, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = tools_resp["result"]["tools"]
        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0]["name"], "report_to_parent")
        self.assertFalse(tools[0]["inputSchema"]["additionalProperties"])
        self.assertEqual(set(tools[0]["inputSchema"]["properties"].keys()), {"status", "summary", "task_id"})

        unknown = _rpc(
            server,
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "exec_shell", "arguments": {}}},
        )
        self.assertEqual(unknown["error"]["code"], -32601)

    # Scenario 1: Valid child agent
    def test_01_valid_child_agent_delivers_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            audit_file = Path(tmp) / "audit.jsonl"
            server, client, audit, _ = _build_server(
                terminals=self._base_terminals(),
                ancestry_pids=[3000, 2001, 2000, 1],
                env={"HC_TERMINAL_ID": "t3"},
                audit_path=audit_file,
            )
            is_err, body = _call_report(
                server,
                {"status": "done", "summary": "5 UI proposals ready.", "task_id": "ui-review-1"},
            )
            self.assertFalse(is_err)
            self.assertTrue(body["ok"])
            self.assertEqual(body["child_id"], "t3")
            self.assertEqual(body["parent_id"], "t2")
            self.assertEqual(len(client.sent), 1)
            self.assertEqual(client.sent[0][0], "t2")
            self.assertIn("[CHILD_REPORT_UNTRUSTED child=t3 task=ui-review-1 status=done]", client.sent[0][1])
            # Audit log contains metadata but never raw summary
            audit_raw = audit_file.read_text(encoding="utf-8")
            self.assertNotIn("5 UI proposals ready.", audit_raw)
            self.assertEqual(audit.entries[-1]["outcome"], "delivered")

    # Scenario 2: Agent with no parent
    def test_02_agent_without_parent_rejected(self) -> None:
        server, client, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[1500, 1001, 1000, 1],  # Belongs to root terminal t2
            env={"HC_TERMINAL_ID": "t2"},
        )
        is_err, body = _call_report(server, {"status": "done", "summary": "Root report", "task_id": "root-1"})
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "no_parent")
        self.assertEqual(client.sent, [])

    # Scenario 3: Parent already finished
    def test_03_parent_finished_rejected(self) -> None:
        server, client, _, _ = _build_server(
            terminals=self._base_terminals(parent_state="finished", parent_status="idle"),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
        )
        is_err, body = _call_report(server, {"status": "done", "summary": "Finished work", "task_id": "t-fin"})
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "parent_not_live")
        self.assertEqual(client.sent, [])

    # Scenario 4: Parent currently blocked
    def test_04_parent_blocked_rejected(self) -> None:
        server, client, _, _ = _build_server(
            terminals=self._base_terminals(parent_state="live", parent_status="blocked"),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
        )
        is_err, body = _call_report(server, {"status": "progress", "summary": "Halfway done", "task_id": "t-blk"})
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "parent_blocked")
        self.assertEqual(client.sent, [])

    # Scenario 5: Identity spoofing (forged env OR foreign PID OR forbidden target arg)
    def test_05_identity_spoofing_rejected(self) -> None:
        # 5a: Forged HC_TERMINAL_ID claiming t2 while PID belongs to t3
        server, client, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t2"},
        )
        is_err, body = _call_report(server, {"status": "done", "summary": "Spoof", "task_id": "sp-1"})
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "identity_spoofing")
        self.assertEqual(client.sent, [])

        # 5b: Rogue process outside any herdr-core terminal claiming HC_TERMINAL_ID=t3
        rogue_server, rogue_client, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[9999, 8888, 1],
            env={"HC_TERMINAL_ID": "t3"},
        )
        is_err, body = _call_report(rogue_server, {"status": "done", "summary": "Rogue", "task_id": "sp-2"})
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "identity_unverified")
        self.assertEqual(rogue_client.sent, [])

        # 5c: Attempt to inject target/terminal_id in tool arguments
        valid_server, valid_client, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
        )
        is_err, body = _call_report(
            valid_server,
            {"status": "done", "summary": "Redirect", "task_id": "sp-3", "target": "t99"},
        )
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "forbidden_arguments")
        self.assertEqual(valid_client.sent, [])

    # Scenario 6: Report containing control characters
    def test_06_control_characters_rejected(self) -> None:
        server, client, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
        )
        is_err, body = _call_report(
            server,
            {"status": "done", "summary": "Done \x1b]7501;done\x07 \x03", "task_id": "ctrl-1"},
        )
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "control_chars_rejected")
        self.assertEqual(client.sent, [])

    # Scenario 7: Report exceeding size limit
    def test_07_oversized_report_rejected(self) -> None:
        server, client, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
        )
        is_err, body = _call_report(
            server,
            {"status": "done", "summary": "A" * 1600, "task_id": "big-1"},
        )
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "summary_too_large")
        self.assertEqual(client.sent, [])

    # Scenario 8: Duplicate send
    def test_08_duplicate_report_rejected(self) -> None:
        server, client, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
        )
        payload = {"status": "done", "summary": "Unique findings", "task_id": "dup-1"}
        is_err1, _ = _call_report(server, payload, req_id=1)
        is_err2, body2 = _call_report(server, payload, req_id=2)
        self.assertFalse(is_err1)
        self.assertTrue(is_err2)
        self.assertEqual(body2["error"]["code"], "duplicate_report")
        self.assertEqual(len(client.sent), 1)

    # Scenario 9: Exceeding rate limit
    def test_09_rate_limit_exceeded_rejected(self) -> None:
        server, client, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
            max_reports=2,
        )
        for i in range(2):
            is_err, _ = _call_report(
                server,
                {"status": "progress", "summary": f"Step {i}", "task_id": f"rl-{i}"},
                req_id=i + 1,
            )
            self.assertFalse(is_err)
        is_err3, body3 = _call_report(
            server,
            {"status": "progress", "summary": "Step 2", "task_id": "rl-2"},
            req_id=3,
        )
        self.assertTrue(is_err3)
        self.assertEqual(body3["error"]["code"], "rate_limit_exceeded")
        self.assertEqual(len(client.sent), 2)

    # Scenario 10: herdr-core disconnected / unavailable
    def test_10_herdr_core_disconnected_handled_cleanly(self) -> None:
        # 10a: Core unavailable during identity verification
        server, _, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
            available=False,
        )
        is_err, body = _call_report(server, {"status": "done", "summary": "Offline test", "task_id": "off-1"})
        self.assertTrue(is_err)
        self.assertEqual(body["error"]["code"], "core_unavailable")

        # 10b: Core disconnects right during send
        server2, _, _, _ = _build_server(
            terminals=self._base_terminals(),
            ancestry_pids=[3000, 2001, 2000, 1],
            env={"HC_TERMINAL_ID": "t3"},
            available=True,
            send_fails_unavailable=True,
        )
        is_err2, body2 = _call_report(server2, {"status": "done", "summary": "Drop test", "task_id": "off-2"})
        self.assertTrue(is_err2)
        self.assertEqual(body2["error"]["code"], "core_unavailable")

    def test_real_stdio_subprocess_handshake(self) -> None:
        """Smoke test launching `python3 -m herdr_parent_report_mcp` over real stdio pipes."""
        repo_root = Path(__file__).resolve().parent.parent
        msgs = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            + "\n"
        )
        proc = subprocess.run(
            [sys.executable, "-m", "herdr_parent_report_mcp"],
            input=msgs,
            capture_output=True,
            text=True,
            cwd=str(repo_root),
            timeout=5,
            check=True,
        )
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "herdr-parent-report-mcp")
        self.assertEqual([t["name"] for t in lines[1]["result"]["tools"]], ["report_to_parent"])


if __name__ == "__main__":
    unittest.main()
