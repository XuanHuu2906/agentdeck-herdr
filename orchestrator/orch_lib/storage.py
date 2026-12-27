"""Atomic locked storage, corruption recovery, path safety, and secret redaction."""

from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import paths

BASE_DIR = paths.config_dir()
SCHEMA_VERSION = "2.0.0"

# Patterns that must never be persisted to project memory or logs
SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd|private[_-]?key)\s*[:=]\s*['\"]?[^\s'\"`]{6,}['\"]?"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{16,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
]

FORBIDDEN_SECRET_FILENAMES = frozenset(
    {".env", ".env.local", ".env.production", ".env.development", "id_rsa", "id_ed25519", "credentials.json", "secrets.json"}
)


def contains_secret(text: str) -> bool:
    return any(p.search(text) for p in SECRET_PATTERNS)


def redact_secrets(text: str) -> str:
    out = text
    for pat in SECRET_PATTERNS:
        out = pat.sub("[REDACTED_SECRET]", out)
    return out


def validate_safe_path(raw_path: str, *, must_exist: bool = True, allow_symlinks_outside: Path | None = None) -> Path:
    if not raw_path or "\x00" in raw_path or any(ord(c) < 0x20 for c in raw_path):
        raise ValueError("Invalid path: contains control characters or is empty.")
    expanded = Path(raw_path).expanduser()
    resolved = expanded.resolve()
    if must_exist and not resolved.exists():
        raise ValueError(f"Path does not exist: {resolved}")
    if allow_symlinks_outside is not None:
        root = allow_symlinks_outside.resolve()
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"Path escapes allowed boundary ({root}): {resolved}") from exc
    return resolved


@contextmanager
def file_lock(lock_path: Path) -> Iterator[None]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def atomic_write_text(path: Path, text: str, *, max_bytes: int | None = None) -> None:
    safe_text = redact_secrets(text)
    if max_bytes is not None and len(safe_text.encode("utf-8")) > max_bytes:
        safe_text = safe_text.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore") + "\n...[truncated]\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_p = path.with_suffix(path.suffix + ".lock")
    with file_lock(lock_p):
        tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
        tmp.write_text(safe_text, encoding="utf-8")
        tmp.replace(path)


def atomic_write_json(path: Path, data: Any) -> None:
    raw = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    atomic_write_text(path, raw)


def safe_load_json(path: Path, default: Any, *, recover_corrupt: bool = True) -> tuple[Any, bool]:
    """Loads JSON; if corrupted, quarantines to `.corrupt-<ts>` and returns `(default, True)`."""
    if not path.exists():
        return (json.loads(json.dumps(default)), False)
    try:
        return (json.loads(path.read_text(encoding="utf-8")), False)
    except (json.JSONDecodeError, OSError):
        if recover_corrupt:
            corrupt_path = path.with_name(f"{path.name}.corrupt-{int(time.time())}")
            try:
                shutil.copy2(path, corrupt_path)
            except OSError:
                pass
            atomic_write_json(path, default)
        return (json.loads(json.dumps(default)), True)
