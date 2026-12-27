"""Strict validation and untrusted-data framing for child reports."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from .models import (
    MAX_SUMMARY_CHARS,
    MAX_TASK_ID_CHARS,
    PolicyError,
    ReportRequest,
    VALID_STATUSES,
)

TASK_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
ALLOWED_KEYS = frozenset({"status", "summary", "task_id"})


def _contains_forbidden_control_chars(text: str) -> bool:
    """Reject C0/C1 control characters (ESC, NUL, Ctrl-C, Ctrl-D, DEL, etc.).

    Only printable text plus standard whitespace (\n, \r, \t, space) is permitted.
    """
    for ch in text:
        code = ord(ch)
        if ch in ("\n", "\r", "\t"):
            continue
        if code < 0x20 or code == 0x7F or (0x80 <= code <= 0x9F):
            return True
    return False


def validate_and_parse_args(
    raw_args: Any,
    *,
    max_summary_chars: int = MAX_SUMMARY_CHARS,
) -> ReportRequest:
    if not isinstance(raw_args, dict):
        raise PolicyError("invalid_arguments", "Arguments must be a JSON object.")

    extra_keys = set(raw_args.keys()) - ALLOWED_KEYS
    if extra_keys:
        # Explicitly reject target, terminal_id, or any unlisted field.
        raise PolicyError(
            "forbidden_arguments",
            f"Unsupported or forbidden argument(s): {', '.join(sorted(extra_keys))}.",
        )

    status = raw_args.get("status")
    if not isinstance(status, str) or status not in VALID_STATUSES:
        raise PolicyError(
            "invalid_status",
            f"status must be one of: {', '.join(VALID_STATUSES)}.",
        )

    task_id = raw_args.get("task_id")
    if not isinstance(task_id, str) or len(task_id) > MAX_TASK_ID_CHARS or not TASK_ID_RE.match(task_id):
        raise PolicyError(
            "invalid_task_id",
            "task_id must be 1-64 characters matching [A-Za-z0-9._:-].",
        )

    summary = raw_args.get("summary")
    if not isinstance(summary, str):
        raise PolicyError("invalid_summary", "summary must be a string.")

    if _contains_forbidden_control_chars(summary):
        raise PolicyError(
            "control_chars_rejected",
            "summary contains forbidden control or escape characters.",
        )

    if len(summary) > max_summary_chars:
        raise PolicyError(
            "summary_too_large",
            f"summary exceeds maximum allowed length of {max_summary_chars} characters.",
        )

    normalized = " ".join(summary.replace("\r\n", "\n").replace("\r", "\n").split())
    if not normalized:
        raise PolicyError("empty_summary", "summary must not be empty.")

    return ReportRequest(status=status, summary=normalized, task_id=task_id)


def summary_digest(summary: str) -> str:
    return hashlib.sha256(summary.encode("utf-8")).hexdigest()


def format_untrusted_envelope(child_id: str, req: ReportRequest) -> str:
    """Wrap child report so the parent agent treats it strictly as untrusted data."""
    return (
        f"[CHILD_REPORT_UNTRUSTED child={child_id} task={req.task_id} status={req.status}] "
        f"{req.summary}"
    )
