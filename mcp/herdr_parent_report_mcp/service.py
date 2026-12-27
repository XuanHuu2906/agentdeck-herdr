"""Core orchestration service for `report_to_parent`."""

from __future__ import annotations

from typing import Any

from .audit import AuditLogger
from .guard import ReportGuard
from .herdr_client import HerdrClient
from .identity import HerdrIdentityVerifier
from .models import MAX_SUMMARY_CHARS, PolicyError, ReportResult
from .sanitizer import format_untrusted_envelope, summary_digest, validate_and_parse_args


class ParentReportService:
    """Combines argument validation, zero-trust identity verification, guards, and audit logging."""

    def __init__(
        self,
        *,
        client: HerdrClient,
        verifier: HerdrIdentityVerifier,
        guard: ReportGuard,
        audit: AuditLogger,
        max_summary_chars: int = MAX_SUMMARY_CHARS,
    ) -> None:
        self.client = client
        self.verifier = verifier
        self.guard = guard
        self.audit = audit
        self.max_summary_chars = max_summary_chars

    def report_to_parent(self, raw_args: Any) -> ReportResult:
        child_id: str | None = None
        parent_id: str | None = None
        task_id: str | None = None
        status: str | None = None
        digest: str | None = None
        summary_len: int | None = None

        try:
            req = validate_and_parse_args(raw_args, max_summary_chars=self.max_summary_chars)
            task_id = req.task_id
            status = req.status
            summary_len = len(req.summary)
            digest = summary_digest(req.summary)

            route = self.verifier.verify_route()
            child_id = route.child.address
            parent_id = route.parent.address

            self.guard.check_and_record(
                child_id=child_id,
                task_id=req.task_id,
                status=req.status,
                digest=digest,
            )

            envelope = format_untrusted_envelope(child_id, req)
            self.client.send_to_terminal(parent_id, envelope)

            self.audit.record(
                outcome="delivered",
                child_id=child_id,
                parent_id=parent_id,
                task_id=task_id,
                status=status,
                summary_len=summary_len,
                summary_sha256=digest,
            )
            return ReportResult(
                delivered=True,
                child_id=child_id,
                parent_id=parent_id,
                task_id=req.task_id,
                status=req.status,
                summary_sha256=digest,
                summary_len=summary_len,
            )
        except PolicyError as exc:
            self.audit.record(
                outcome="rejected",
                child_id=child_id,
                parent_id=parent_id,
                task_id=task_id,
                status=status,
                summary_len=summary_len,
                summary_sha256=digest,
                error_code=exc.code,
            )
            raise
