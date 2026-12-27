"""Privacy-preserving JSONL audit logger (metadata + hash only, never raw report text)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class AuditLogger:
    """Appends structured audit entries without persisting sensitive report contents."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.entries: list[dict[str, Any]] = []

    def record(
        self,
        *,
        outcome: str,
        child_id: str | None = None,
        parent_id: str | None = None,
        task_id: str | None = None,
        status: str | None = None,
        summary_len: int | None = None,
        summary_sha256: str | None = None,
        error_code: str | None = None,
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "timestamp_ms": int(time.time() * 1000),
            "tool": "report_to_parent",
            "outcome": outcome,
            "child_id": child_id,
            "parent_id": parent_id,
            "task_id": task_id,
            "status": status,
            "summary_len": summary_len,
            "summary_sha256": summary_sha256,
            "error_code": error_code,
        }
        self.entries.append(entry)
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
        return entry
