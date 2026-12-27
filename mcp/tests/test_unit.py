"""Unit tests for validation, guards, audit privacy, and zero-trust identity verification."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from herdr_parent_report_mcp.audit import AuditLogger
from herdr_parent_report_mcp.guard import ReportGuard
from herdr_parent_report_mcp.identity import HerdrIdentityVerifier
from herdr_parent_report_mcp.models import PolicyError, TerminalRecord
from herdr_parent_report_mcp.sanitizer import (
    format_untrusted_envelope,
    summary_digest,
    validate_and_parse_args,
)
from tests.fakes import FakeAncestry, FakeClock, FakeHerdrClient


class TestSanitizer(unittest.TestCase):
    def test_valid_args_and_untrusted_envelope(self) -> None:
        req = validate_and_parse_args(
            {"status": "done", "summary": "Completed   review\nof module.", "task_id": "task-42"}
        )
        self.assertEqual(req.status, "done")
        self.assertEqual(req.summary, "Completed review of module.")
        env = format_untrusted_envelope("t3", req)
        self.assertTrue(env.startswith("[CHILD_REPORT_UNTRUSTED child=t3 task=task-42 status=done] "))

    def test_rejects_forbidden_target_and_terminal_id(self) -> None:
        for bad_key in ("target", "terminal_id", "command"):
            with self.assertRaises(PolicyError) as ctx:
                validate_and_parse_args(
                    {"status": "done", "summary": "ok", "task_id": "t1", bad_key: "t2"}
                )
            self.assertEqual(ctx.exception.code, "forbidden_arguments")

    def test_rejects_control_characters(self) -> None:
        for bad in ("\x1b[31mred\x1b[0m", "hello\x03world", "null\x00byte", "\x1b]7501;done\x07"):
            with self.assertRaises(PolicyError) as ctx:
                validate_and_parse_args({"status": "progress", "summary": bad, "task_id": "t1"})
            self.assertEqual(ctx.exception.code, "control_chars_rejected")

    def test_rejects_oversized_summary(self) -> None:
        with self.assertRaises(PolicyError) as ctx:
            validate_and_parse_args({"status": "done", "summary": "x" * 1501, "task_id": "t1"})
        self.assertEqual(ctx.exception.code, "summary_too_large")


class TestGuard(unittest.TestCase):
    def test_dedup_and_window_expiry(self) -> None:
        clk = FakeClock()
        guard = ReportGuard(max_reports=5, rate_window_s=60.0, dedup_window_s=120.0, clock=clk)
        d = summary_digest("same text")
        guard.check_and_record(child_id="t3", task_id="job-1", status="done", digest=d)
        with self.assertRaises(PolicyError) as ctx:
            guard.check_and_record(child_id="t3", task_id="job-1", status="done", digest=d)
        self.assertEqual(ctx.exception.code, "duplicate_report")

        clk.advance(121.0)
        guard.check_and_record(child_id="t3", task_id="job-1", status="done", digest=d)

    def test_rate_limit(self) -> None:
        clk = FakeClock()
        guard = ReportGuard(max_reports=3, rate_window_s=60.0, dedup_window_s=120.0, clock=clk)
        for i in range(3):
            guard.check_and_record(child_id="t3", task_id=f"job-{i}", status="progress", digest=summary_digest(f"m{i}"))
        with self.assertRaises(PolicyError) as ctx:
            guard.check_and_record(child_id="t3", task_id="job-3", status="progress", digest=summary_digest("m3"))
        self.assertEqual(ctx.exception.code, "rate_limit_exceeded")


class TestAuditPrivacy(unittest.TestCase):
    def test_audit_log_never_stores_raw_summary(self) -> None:
        secret = "TOP_SECRET_TOKEN_XYZ_999"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            logger = AuditLogger(path)
            logger.record(
                outcome="delivered",
                child_id="t3",
                parent_id="t2",
                task_id="sec-1",
                status="done",
                summary_len=len(secret),
                summary_sha256=summary_digest(secret),
            )
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn(secret, raw)
            parsed = json.loads(raw.strip())
            self.assertEqual(parsed["summary_sha256"], summary_digest(secret))


class TestIdentityVerifier(unittest.TestCase):
    def test_rejects_spoofed_env_when_ancestry_disagrees(self) -> None:
        client = FakeHerdrClient(
            {
                "t2": TerminalRecord("t2", "live", "working", None, 1000, 1001),
                "t3": TerminalRecord("t3", "live", "working", "t2", 2000, 2001),
            }
        )
        verifier = HerdrIdentityVerifier(
            client=client,
            ancestry=FakeAncestry([3000, 2001, 2000, 1]),
            env={"HC_TERMINAL_ID": "t99"},  # Forged env var
        )
        with self.assertRaises(PolicyError) as ctx:
            verifier.verify_route()
        self.assertEqual(ctx.exception.code, "identity_spoofing")

    def test_rejects_parent_returned_to_plain_shell(self) -> None:
        client = FakeHerdrClient(
            {
                "t2": TerminalRecord(
                    "t2", "live", None, None, 1000, 1001,
                    reported=False, agent_app=None, foreground_name="bash",
                ),
                "t3": TerminalRecord("t3", "live", "working", "t2", 2000, 2001),
            }
        )
        verifier = HerdrIdentityVerifier(
            client=client,
            ancestry=FakeAncestry([3000, 2001, 2000, 1]),
            env={"HC_TERMINAL_ID": "t3"},
        )
        with self.assertRaises(PolicyError) as ctx:
            verifier.verify_route()
        self.assertEqual(ctx.exception.code, "parent_not_agent")

    def test_rejects_world_writable_hc_binary(self) -> None:
        from herdr_parent_report_mcp.herdr_client import HerdrCliClient
        with tempfile.TemporaryDirectory() as tmp:
            fake_hc = Path(tmp) / "hc"
            fake_hc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_hc.chmod(0o777)
            cli = HerdrCliClient(hc_binary=str(fake_hc))
            with self.assertRaises(PolicyError) as ctx:
                cli.list_live_addresses()
            self.assertEqual(ctx.exception.code, "unsafe_executable")


if __name__ == "__main__":
    unittest.main()
