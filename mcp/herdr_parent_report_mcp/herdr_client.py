"""Restricted herdr-core CLI client (fixed allowlist: ls, get, send without --force)."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Any, Protocol

from .models import CoreUnavailableError, PolicyError, TerminalRecord

ADDR_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,128}$")


class HerdrClient(Protocol):
    def list_live_addresses(self) -> list[str]: ...
    def get_terminal(self, address: str) -> TerminalRecord | None: ...
    def send_to_terminal(self, address: str, text: str) -> dict[str, Any]: ...


def _parse_status(raw: Any) -> str | None:
    if isinstance(raw, str):
        return raw
    if isinstance(raw, dict):
        state = raw.get("state")
        return state if isinstance(state, str) else None
    return None


def _parse_terminal_record(data: dict[str, Any]) -> TerminalRecord:
    fg = data.get("foreground")
    fg_pid = fg.get("pid") if isinstance(fg, dict) and isinstance(fg.get("pid"), int) else None
    fg_name = fg.get("name") if isinstance(fg, dict) and isinstance(fg.get("name"), str) else None
    pid = data.get("pid") if isinstance(data.get("pid"), int) else None
    raw_status = data.get("status")
    agent_app = raw_status.get("app") if isinstance(raw_status, dict) and isinstance(raw_status.get("app"), str) else None
    reported = bool(data.get("reported", False))
    return TerminalRecord(
        address=str(data.get("address", "")),
        state=str(data.get("state", "unknown")),
        status=_parse_status(raw_status),
        parent=data.get("parent") if isinstance(data.get("parent"), str) else None,
        pid=pid,
        foreground_pid=fg_pid,
        name=data.get("name") if isinstance(data.get("name"), str) else None,
        reported=reported,
        agent_app=agent_app,
        foreground_name=fg_name,
    )


class HerdrCliClient:
    """Invokes `hc` with fixed argument lists (shell=False, never --force)."""

    def __init__(self, *, hc_binary: str | None = None, timeout_s: float = 10.0) -> None:
        if hc_binary is not None:
            resolved = hc_binary
        else:
            found = shutil.which("hc")
            local_hc = Path.home() / ".local" / "bin" / "hc"
            resolved = found or (str(local_hc) if local_hc.exists() else "hc")
        self.hc_binary = resolved
        self.timeout_s = timeout_s

    def _verify_executable_integrity(self) -> None:
        exe = Path(self.hc_binary)
        if not exe.is_absolute():
            found = shutil.which(self.hc_binary)
            if not found:
                raise CoreUnavailableError("hc binary not found")
            exe = Path(found)
        try:
            st = exe.stat()
        except OSError as exc:
            raise CoreUnavailableError(f"hc binary inaccessible: {exc}") from exc
        if not stat.S_ISREG(st.st_mode) or not os.access(exe, os.X_OK):
            raise PolicyError("unsafe_executable", "hc path is not a regular executable file.")
        if st.st_mode & stat.S_IWOTH:
            raise PolicyError("unsafe_executable", "hc binary is world-writable.")

    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self._verify_executable_integrity()
        try:
            return subprocess.run(
                [self.hc_binary, *args],
                capture_output=True,
                text=True,
                shell=False,
                timeout=self.timeout_s,
                check=False,
            )
        except FileNotFoundError as exc:
            raise CoreUnavailableError("hc binary not found") from exc
        except subprocess.TimeoutExpired as exc:
            raise CoreUnavailableError("herdr-core command timed out") from exc
        except OSError as exc:
            raise CoreUnavailableError(f"failed to invoke hc: {exc}") from exc

    def list_live_addresses(self) -> list[str]:
        proc = self._run(["ls", "--json"])
        if proc.returncode != 0:
            raise CoreUnavailableError(proc.stderr.strip() or f"hc ls failed (exit {proc.returncode})")
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise CoreUnavailableError("invalid JSON from hc ls") from exc
        terms = payload.get("terminals", []) if isinstance(payload, dict) else []
        return [
            t["address"]
            for t in terms
            if isinstance(t, dict) and t.get("state") == "live" and isinstance(t.get("address"), str)
        ]

    def get_terminal(self, address: str) -> TerminalRecord | None:
        if not ADDR_RE.match(address):
            return None
        proc = self._run(["get", address, "--json"])
        if proc.returncode == 3:  # not_found
            return None
        if proc.returncode != 0:
            raise CoreUnavailableError(proc.stderr.strip() or f"hc get failed (exit {proc.returncode})")
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise CoreUnavailableError("invalid JSON from hc get") from exc
        if not isinstance(data, dict):
            return None
        return _parse_terminal_record(data)

    def send_to_terminal(self, address: str, text: str) -> dict[str, Any]:
        if not ADDR_RE.match(address):
            raise PolicyError("invalid_target", "Verified parent address format is invalid.")
        # Never pass --force; respect blocked state at core level as defense in depth.
        proc = self._run(["send", "--json", address, text])
        if proc.returncode == 9:  # blocked
            raise PolicyError("parent_blocked", "Parent terminal is currently blocked awaiting approval.")
        if proc.returncode == 11:  # finished
            raise PolicyError("parent_not_live", "Parent terminal is no longer live.")
        if proc.returncode == 3:  # not_found
            raise PolicyError("parent_not_found", "Parent terminal was not found.")
        if proc.returncode != 0:
            raise CoreUnavailableError(proc.stderr.strip() or f"hc send failed (exit {proc.returncode})")
        try:
            return json.loads(proc.stdout) if proc.stdout.strip() else {"ok": True}
        except json.JSONDecodeError:
            return {"ok": True}
