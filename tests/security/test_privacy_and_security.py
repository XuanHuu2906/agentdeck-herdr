"""Repository-wide security, secret, privacy, symlink, and asset hygiene tests."""

from __future__ import annotations

import json
import os
import re
import struct
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

SECRET_REGEXES = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]

# Detect hardcoded personal home paths or forbidden bypass flags in distributed code/defaults
HARDCODED_HOME_RE = re.compile(r"/home/[a-zA-Z0-9._-]+/")
DANGEROUS_FLAG_RE = re.compile(r"(--dangerously-skip-permissions|codex\s+--yolo)")


def _iter_repo_files() -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git", "dist", "__pycache__")]
        for fn in filenames:
            out.append(Path(dirpath) / fn)
    return out


class TestSecurityAndPrivacy(unittest.TestCase):
    def test_no_external_symlinks(self) -> None:
        root = REPO_ROOT.resolve()
        for p in _iter_repo_files():
            if p.is_symlink():
                target = p.resolve()
                target.relative_to(root)

    def test_no_secrets_or_hardcoded_home_paths(self) -> None:
        # Exclude test files that intentionally contain synthetic secret fixtures
        for p in _iter_repo_files():
            rel = str(p.relative_to(REPO_ROOT))
            if rel.startswith("tests/") or rel.startswith("mcp/tests/") or p.suffix in (".png", ".jpg", ".webp"):
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            for pat in SECRET_REGEXES:
                self.assertIsNone(pat.search(text), f"Potential secret pattern in {rel}")
            # Allow example placeholder /home/user/ only in UI placeholder hints, never real user paths
            for m in HARDCODED_HOME_RE.finditer(text):
                self.assertEqual(m.group(0), "/home/user/", f"Hardcoded home path {m.group(0)!r} in {rel}")
            if not rel.endswith(".md"):
                self.assertIsNone(DANGEROUS_FLAG_RE.search(text), f"Dangerous CLI flag in {rel}")

    def test_all_json_files_valid(self) -> None:
        for p in _iter_repo_files():
            if p.suffix == ".json":
                with p.open("r", encoding="utf-8") as fh:
                    json.load(fh)

    def test_png_assets_have_no_text_metadata_chunks(self) -> None:
        for p in _iter_repo_files():
            if p.suffix.lower() != ".png":
                continue
            data = p.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            pos = 8
            while pos < len(data):
                length = struct.unpack(">I", data[pos:pos + 4])[0]
                ctype = data[pos + 4:pos + 8]
                pos += 12 + length
                self.assertNotIn(ctype, {b"tEXt", b"iTXt", b"zTXt", b"eXIf"}, f"Metadata chunk {ctype!r} in {p}")

    def test_public_defaults_are_safe(self) -> None:
        cfg = json.loads((REPO_ROOT / "orchestrator" / "defaults" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["default_profile"], "balanced")
        self.assertFalse(cfg["git_policy"]["auto_commit"])
        self.assertFalse(cfg["git_policy"]["auto_push"])
        self.assertFalse(cfg["git_policy"]["auto_deploy"])
        self.assertFalse(cfg["mcp"]["auto_reporting"])
        self.assertFalse(cfg["telemetry"])


if __name__ == "__main__":
    unittest.main()
