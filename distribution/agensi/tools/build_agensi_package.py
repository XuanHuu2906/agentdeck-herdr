#!/usr/bin/env python3
"""Deterministic Agensi Free Skill ZIP Builder and Security/Compliance Linter."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SRC = REPO_ROOT / "distribution" / "agensi" / "free"
DEFAULT_OUT = REPO_ROOT / "dist" / "agensi" / "agentdeck-orchestrator-free-v0.1.3.zip"

MAX_ZIP_BYTES = 5 * 1024 * 1024  # Strict 5 MB limit (also satisfies 50 MB)
MAX_ZIP_FILES = 100              # Strict 100 files limit (also satisfies 1,000)
MAX_SCRIPT_BYTES = 20000         # Strict 20 KB per script

ALLOWED_TEXT_EXTENSIONS = frozenset({".md", ".py", ".json", ".txt"})
ALLOWED_EXTENSIONLESS = frozenset({"LICENSE", "NOTICE"})
FORBIDDEN_DIR_NAMES = frozenset({".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv"})

SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
PERSONAL_PATH_RE = re.compile(r"(?:/home/[A-Za-z0-9._-]+/|/Users/[A-Za-z0-9._-]+/)")
DANGEROUS_CODE_PATTERNS = [
    ("eval_call", re.compile(r"\beval\s*\(")),
    ("exec_call", re.compile(r"\bexec\s*\(")),
    ("shell_true", re.compile(r"\bshell\s*=\s*True\b")),
    ("curl_to_shell", re.compile(r"curl\b.*\|\s*(?:ba)?sh")),
]
FORBIDDEN_IMPORTS = frozenset({
    "urllib", "urllib3", "http", "socket", "requests", "httpx", "aiohttp",
    "ftplib", "smtplib", "telnetlib", "xmlrpc",
})


def _parse_frontmatter(skill_md: str) -> tuple[dict[str, str], list[str]]:
    errors: list[str] = []
    lines = skill_md.splitlines()
    if len(lines) < 3 or lines[0].strip() != "---":
        return {}, ["SKILL.md must begin with YAML frontmatter ('---')."]
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, ["SKILL.md YAML frontmatter is missing closing '---'."]
    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    if not meta.get("name"):
        errors.append("SKILL.md frontmatter missing required 'name'.")
    if not meta.get("description"):
        errors.append("SKILL.md frontmatter missing required 'description'.")
    return meta, errors


def _audit_python_script(path: Path, rel: str, sibling_names: set[str]) -> list[str]:
    errors: list[str] = []
    size = path.stat().st_size
    if size > MAX_SCRIPT_BYTES:
        errors.append(f"{rel} exceeds {MAX_SCRIPT_BYTES} bytes ({size} bytes).")
    text = path.read_text(encoding="utf-8")
    for label, pat in DANGEROUS_CODE_PATTERNS:
        if pat.search(text):
            errors.append(f"{rel} contains forbidden pattern '{label}'.")
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError as exc:
        errors.append(f"{rel} syntax error: {exc}")
        return errors

    stdlib = getattr(sys, "stdlib_module_names", frozenset())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top in sibling_names:
                    errors.append(f"{rel} imports sibling script '{top}' (scripts must be standalone).")
                if top in FORBIDDEN_IMPORTS:
                    errors.append(f"{rel} imports forbidden network module '{top}'.")
                if stdlib and top not in stdlib:
                    errors.append(f"{rel} imports non-stdlib module '{top}'.")
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                errors.append(f"{rel} uses relative import (scripts must be standalone).")
            if node.module:
                top = node.module.split(".")[0]
                if top in sibling_names:
                    errors.append(f"{rel} imports sibling script '{top}' (scripts must be standalone).")
                if top in FORBIDDEN_IMPORTS:
                    errors.append(f"{rel} imports forbidden network module '{top}'.")
                if stdlib and top not in stdlib:
                    errors.append(f"{rel} imports non-stdlib module '{top}'.")
    return errors


def validate_source_tree(src_dir: Path) -> tuple[list[Path], list[str], dict[str, Any]]:
    errors: list[str] = []
    files: list[Path] = []
    if not src_dir.is_dir():
        return [], [f"Source directory does not exist: {src_dir}"], {}

    src_res = src_dir.resolve()
    for dirpath, dirnames, filenames in os.walk(src_res, followlinks=False):
        for d in list(dirnames):
            dp = Path(dirpath) / d
            if dp.is_symlink():
                errors.append(f"Symlink directory disallowed: {dp.relative_to(src_res)}")
                dirnames.remove(d)
            elif d in FORBIDDEN_DIR_NAMES:
                errors.append(f"Forbidden directory present: {dp.relative_to(src_res)}")
                dirnames.remove(d)
        dirnames.sort()
        for fn in sorted(filenames):
            fp = Path(dirpath) / fn
            rel = str(fp.relative_to(src_res)).replace("\\", "/")
            if fp.is_symlink():
                errors.append(f"Symlink file disallowed: {rel}")
                continue
            if fp.suffix == ".pyc" or fn == ".DS_Store":
                errors.append(f"Disallowed cache/system file: {rel}")
                continue
            if fp.suffix not in ALLOWED_TEXT_EXTENSIONS and fn not in ALLOWED_EXTENSIONLESS:
                errors.append(f"Disallowed non-text or unknown file type: {rel}")
                continue
            files.append(fp)

    rel_set = {str(f.relative_to(src_res)).replace("\\", "/") for f in files}
    for req in ("SKILL.md", "LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"):
        if req not in rel_set:
            errors.append(f"Missing required package file: {req}")

    if len(files) > MAX_ZIP_FILES:
        errors.append(f"File count ({len(files)}) exceeds limit ({MAX_ZIP_FILES}).")

    frontmatter: dict[str, str] = {}
    if "SKILL.md" in rel_set:
        frontmatter, fm_errors = _parse_frontmatter((src_res / "SKILL.md").read_text(encoding="utf-8"))
        errors.extend(fm_errors)

    script_stems = {
        f.stem for f in files
        if str(f.relative_to(src_res)).replace("\\", "/").startswith("scripts/") and f.suffix == ".py"
    }

    for fp in files:
        rel = str(fp.relative_to(src_res)).replace("\\", "/")
        raw = fp.read_bytes()
        if b"\x00" in raw:
            errors.append(f"Binary NUL byte detected in text file: {rel}")
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            errors.append(f"Non-UTF-8 file detected: {rel}")
            continue

        for pat in SECRET_PATTERNS:
            if pat.search(text):
                errors.append(f"Potential secret pattern detected in {rel}")
        for m in PERSONAL_PATH_RE.finditer(text):
            if m.group(0) not in ("/home/user/", "/Users/user/"):
                errors.append(f"Personal home path {m.group(0)!r} detected in {rel}")

        if rel.startswith("scripts/") and fp.suffix == ".py":
            errors.extend(_audit_python_script(fp, rel, script_stems))

    summary = {
        "file_count": len(files),
        "frontmatter": frontmatter,
        "scripts": sorted(f"{s}.py" for s in script_stems),
    }
    return files, errors, summary


def build_zip(src_dir: Path, out_zip: Path) -> dict[str, Any]:
    files, errors, summary = validate_source_tree(src_dir)
    if errors:
        return {"ok": False, "errors": errors, "summary": summary}

    src_res = src_dir.resolve()
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    fixed_dt = (2026, 1, 1, 0, 0, 0)

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fp in files:
            rel = str(fp.relative_to(src_res)).replace("\\", "/")
            info = zipfile.ZipInfo(filename=rel, date_time=fixed_dt)
            info.compress_type = zipfile.ZIP_DEFLATED
            mode = 0o755 if fp.suffix == ".py" else 0o644
            info.external_attr = (0o100000 | mode) << 16
            zf.writestr(info, fp.read_bytes())

    zip_bytes = out_zip.stat().st_size
    if zip_bytes > MAX_ZIP_BYTES:
        return {"ok": False, "errors": [f"ZIP size ({zip_bytes}) exceeds limit ({MAX_ZIP_BYTES})."], "summary": summary}

    sha256 = hashlib.sha256(out_zip.read_bytes()).hexdigest()
    # Verify archive structure
    with zipfile.ZipFile(out_zip, "r") as zf:
        names = zf.namelist()
        if "SKILL.md" not in names:
            return {"ok": False, "errors": ["SKILL.md missing at ZIP root."], "summary": summary}

    return {
        "ok": True,
        "output_zip": str(out_zip),
        "zip_bytes": zip_bytes,
        "sha256": sha256,
        "files": names,
        "summary": summary,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and validate the AgentDeck Free Agensi ZIP.")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    if args.check_only:
        _, errors, summary = validate_source_tree(args.src)
        res = {"ok": len(errors) == 0, "errors": errors, "summary": summary}
    else:
        res = build_zip(args.src, args.out)

    sys.stdout.write(json.dumps(res, ensure_ascii=False, indent=2) + "\n")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
