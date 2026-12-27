"""Authoritative child/parent identity verification via OS PID ancestry + herdr-core."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from .herdr_client import HerdrClient
from .models import PolicyError, TerminalRecord, VerifiedRoute


class ProcessAncestryProvider(Protocol):
    """Returns ordered ancestor PIDs starting from the current process up to PID 1."""

    def ancestor_pids(self) -> list[int]: ...


PLAIN_SHELLS = frozenset({"sh", "bash", "zsh", "fish", "dash", "ksh", "csh", "tcsh", "nu", "pwsh", "powershell"})


class LinuxProcAncestry:
    """Reads kernel `/proc/<pid>/stat` to build an unforgeable OS process ancestry chain.

    Also checks monotonic `starttime` (field 22) along the ancestry chain to detect PID reuse.
    """

    def __init__(self, *, start_pid: int | None = None, max_depth: int = 64) -> None:
        self.start_pid = start_pid
        self.max_depth = max_depth

    def ancestor_pids(self) -> list[int]:
        pid = self.start_pid if self.start_pid is not None else os.getpid()
        chain: list[int] = []
        seen: set[int] = set()
        child_start_ticks: int | None = None
        for _ in range(self.max_depth):
            if pid <= 0 or pid in seen:
                break
            info = self._read_ppid_and_starttime(pid)
            if info is None:
                break
            ppid, start_ticks = info
            # A genuine ancestor cannot have started AFTER its child (guards against PID reuse).
            if child_start_ticks is not None and start_ticks > child_start_ticks:
                break
            seen.add(pid)
            chain.append(pid)
            child_start_ticks = start_ticks
            if ppid <= 0 or ppid == pid:
                break
            pid = ppid
        return chain

    @staticmethod
    def _read_ppid_and_starttime(pid: int) -> tuple[int, int] | None:
        try:
            stat_text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        except OSError:
            return None
        # Process name inside (...) may contain spaces/parentheses; split on the last ')'.
        rparen = stat_text.rfind(")")
        if rparen == -1:
            return None
        fields = stat_text[rparen + 2 :].split()
        # After ')': fields[0]=state (field 3), fields[1]=ppid (field 4), fields[19]=starttime (field 22)
        if len(fields) < 20:
            return None
        try:
            return int(fields[1]), int(fields[19])
        except ValueError:
            return None


class HerdrIdentityVerifier:
    """Verifies child and parent terminals strictly from OS ancestry + herdr-core state.

    Environment variables (e.g. HC_TERMINAL_ID) are NEVER trusted as proof of identity;
    they are only cross-checked to detect spoofing attempts.
    """

    def __init__(
        self,
        *,
        client: HerdrClient,
        ancestry: ProcessAncestryProvider,
        env: Mapping[str, str],
    ) -> None:
        self.client = client
        self.ancestry = ancestry
        self.env = env

    def verify_route(self) -> VerifiedRoute:
        chain = self.ancestry.ancestor_pids()
        if not chain:
            raise PolicyError("identity_unverified", "Unable to inspect OS process ancestry.")

        # Map PID -> distance from current MCP process (smaller = closer child terminal).
        pid_distance = {pid: idx for idx, pid in enumerate(chain)}

        live_addresses = self.client.list_live_addresses()
        best_match: tuple[int, TerminalRecord] | None = None

        for addr in live_addresses:
            rec = self.client.get_terminal(addr)
            if rec is None or rec.state != "live":
                continue
            matched_distances = [
                pid_distance[p]
                for p in (rec.pid, rec.foreground_pid)
                if p is not None and p in pid_distance
            ]
            if matched_distances:
                dist = min(matched_distances)
                if best_match is None or dist < best_match[0]:
                    best_match = (dist, rec)

        if best_match is None:
            raise PolicyError(
                "identity_unverified",
                "Current process does not belong to any verified live herdr-core terminal.",
            )

        child = best_match[1]

        # Cross-check HC_TERMINAL_ID if present to explicitly catch spoofing attempts.
        claimed_id = self.env.get("HC_TERMINAL_ID")
        if claimed_id is not None and claimed_id.strip() and claimed_id.strip() != child.address:
            raise PolicyError(
                "identity_spoofing",
                f"Environment HC_TERMINAL_ID ({claimed_id.strip()}) conflicts with OS-verified terminal ({child.address}).",
            )

        if not child.parent:
            raise PolicyError(
                "no_parent",
                f"Verified terminal {child.address} has no parent agent.",
            )

        parent = self.client.get_terminal(child.parent)
        if parent is None:
            raise PolicyError(
                "parent_not_found",
                f"Parent terminal {child.parent} does not exist in herdr-core.",
            )

        if parent.state != "live":
            raise PolicyError(
                "parent_not_live",
                f"Parent terminal {parent.address} is not live (state={parent.state}).",
            )

        if parent.status == "blocked":
            raise PolicyError(
                "parent_blocked",
                f"Parent terminal {parent.address} is currently blocked awaiting user approval.",
            )

        # Ensure parent is still running an active AI CLI (not returned to a plain shell).
        if parent.status is None or (not parent.reported and parent.agent_app is None):
            raise PolicyError(
                "parent_not_agent",
                f"Parent terminal {parent.address} is no longer reporting as an active AI agent.",
            )
        if parent.foreground_name and parent.foreground_name.lower() in PLAIN_SHELLS and parent.agent_app is None:
            raise PolicyError(
                "parent_not_agent",
                f"Parent terminal {parent.address} returned to plain shell ({parent.foreground_name}).",
            )

        return VerifiedRoute(child=child, parent=parent)
