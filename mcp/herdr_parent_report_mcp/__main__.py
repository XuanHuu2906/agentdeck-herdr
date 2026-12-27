"""CLI entrypoint for `python3 -m herdr_parent_report_mcp`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .audit import AuditLogger
from .guard import ReportGuard
from .herdr_client import HerdrCliClient
from .identity import HerdrIdentityVerifier, LinuxProcAncestry
from .mcp_server import McpStdioServer
from .service import ParentReportService


def main() -> int:
    audit_path_env = os.environ.get("HERDR_MCP_AUDIT_LOG")
    audit_path = Path(audit_path_env) if audit_path_env else None
    client = HerdrCliClient()
    verifier = HerdrIdentityVerifier(
        client=client,
        ancestry=LinuxProcAncestry(),
        env=os.environ,
    )
    service = ParentReportService(
        client=client,
        verifier=verifier,
        guard=ReportGuard(),
        audit=AuditLogger(audit_path),
    )
    server = McpStdioServer(service=service)
    return server.serve_forever(sys.stdin, sys.stdout)


if __name__ == "__main__":
    raise SystemExit(main())
