"""Domain models and structured error types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

VALID_STATUSES = ("progress", "done", "blocked")
ReportStatus = Literal["progress", "done", "blocked"]

MAX_SUMMARY_CHARS = 1500
MAX_TASK_ID_CHARS = 64


class PolicyError(Exception):
    """Structured rejection raised by any security or policy layer."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class CoreUnavailableError(PolicyError):
    """Raised when herdr-core cannot be reached or returns an unavailable error."""

    def __init__(self, message: str = "herdr-core is unavailable") -> None:
        super().__init__("core_unavailable", message)


@dataclass(frozen=True)
class TerminalRecord:
    address: str
    state: str
    status: str | None
    parent: str | None
    pid: int | None
    foreground_pid: int | None
    name: str | None = None
    reported: bool = True
    agent_app: str | None = None
    foreground_name: str | None = None


@dataclass(frozen=True)
class VerifiedRoute:
    child: TerminalRecord
    parent: TerminalRecord


@dataclass(frozen=True)
class ReportRequest:
    status: ReportStatus
    summary: str
    task_id: str


@dataclass(frozen=True)
class ReportResult:
    delivered: bool
    child_id: str
    parent_id: str
    task_id: str
    status: str
    summary_sha256: str
    summary_len: int
