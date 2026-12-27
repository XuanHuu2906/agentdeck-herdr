"""Sliding-window rate limiting and duplicate-report suppression."""

from __future__ import annotations

import time
from collections import deque
from typing import Callable

from .models import PolicyError


class ReportGuard:
    """Enforces per-child rate limits and deduplication within a time window."""

    def __init__(
        self,
        *,
        max_reports: int = 5,
        rate_window_s: float = 60.0,
        dedup_window_s: float = 120.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_reports = max_reports
        self.rate_window_s = rate_window_s
        self.dedup_window_s = dedup_window_s
        self._clock = clock
        self._timestamps: dict[str, deque[float]] = {}
        self._seen: dict[tuple[str, str, str, str], float] = {}

    def check_and_record(
        self,
        *,
        child_id: str,
        task_id: str,
        status: str,
        digest: str,
    ) -> None:
        now = self._clock()
        self._prune(child_id, now)

        dedup_key = (child_id, task_id, status, digest)
        last_sent = self._seen.get(dedup_key)
        if last_sent is not None and (now - last_sent) < self.dedup_window_s:
            raise PolicyError(
                "duplicate_report",
                "Identical report for this task_id and status was already sent recently.",
            )

        bucket = self._timestamps.setdefault(child_id, deque())
        if len(bucket) >= self.max_reports:
            raise PolicyError(
                "rate_limit_exceeded",
                f"Rate limit exceeded: max {self.max_reports} reports per {int(self.rate_window_s)}s.",
            )

        bucket.append(now)
        self._seen[dedup_key] = now

    def _prune(self, child_id: str, now: float) -> None:
        bucket = self._timestamps.get(child_id)
        if bucket is not None:
            cutoff = now - self.rate_window_s
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

        expired = [k for k, ts in self._seen.items() if (now - ts) >= self.dedup_window_s]
        for k in expired:
            del self._seen[k]
