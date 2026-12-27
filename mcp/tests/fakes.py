"""Deterministic fakes for simulated herdr-core, OS process ancestry, and clock."""

from __future__ import annotations

from typing import Any

from herdr_parent_report_mcp.models import CoreUnavailableError, PolicyError, TerminalRecord


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeAncestry:
    def __init__(self, pids: list[int]) -> None:
        self._pids = list(pids)

    def ancestor_pids(self) -> list[int]:
        return list(self._pids)


class FakeHerdrClient:
    def __init__(
        self,
        terminals: dict[str, TerminalRecord] | None = None,
        *,
        available: bool = True,
        send_fails_unavailable: bool = False,
    ) -> None:
        self.terminals: dict[str, TerminalRecord] = dict(terminals or {})
        self.available = available
        self.send_fails_unavailable = send_fails_unavailable
        self.sent: list[tuple[str, str]] = []

    def list_live_addresses(self) -> list[str]:
        if not self.available:
            raise CoreUnavailableError("simulated herdr-core disconnect")
        return [addr for addr, rec in self.terminals.items() if rec.state == "live"]

    def get_terminal(self, address: str) -> TerminalRecord | None:
        if not self.available:
            raise CoreUnavailableError("simulated herdr-core disconnect")
        return self.terminals.get(address)

    def send_to_terminal(self, address: str, text: str) -> dict[str, Any]:
        if not self.available or self.send_fails_unavailable:
            raise CoreUnavailableError("simulated herdr-core disconnect during send")
        rec = self.terminals.get(address)
        if rec is None:
            raise PolicyError("parent_not_found", "not found")
        if rec.state != "live":
            raise PolicyError("parent_not_live", "not live")
        if rec.status == "blocked":
            raise PolicyError("parent_blocked", "blocked")
        self.sent.append((address, text))
        return {"started": True, "status": rec.status or "idle"}
