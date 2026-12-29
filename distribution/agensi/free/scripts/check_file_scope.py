#!/usr/bin/env python3
"""Standalone stdlib file scope, symlink alias, and Git baseline integrity validator."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.2"
MAX_INPUT_BYTES = 262144
MAX_HASH_BYTES = 1048576

VALID_ROLES = frozenset({
    "leader", "architect", "backend-developer", "frontend-developer",
    "ml-engineer", "code-reviewer", "tester", "devops-engineer",
})
READ_ONLY_ROLES = frozenset({"architect", "code-reviewer"})
SENSITIVE_DIRS = frozenset({".ssh", ".aws", ".gnupg", ".kube", ".docker"})
FORBIDDEN_SECRET_RE = re.compile(r"(?i)(?:^\.env(?:\..+)?$|\.(?:pem|key|p12|pfx|jks|kdbx)$|^(?:id_rsa|id_ed25519|credentials\.json|secrets\.json|\.npmrc|\.pypirc|\.netrc)$)")
DRIVE_RE = re.compile(r"^[A-Za-z]:")
GIT_SAFE_FLAGS = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "diff.external=", "-c", "core.quotepath=false", "-c", "core.autocrlf=false"]


def _fail(code: str, message: str, exit_code: int = 2) -> int:
    sys.stdout.write(json.dumps({"ok": False, "schema_version": SCHEMA_VERSION, "error_code": code, "error": message}, ensure_ascii=False, indent=2) + "\n")
    sys.stderr.write(f"check_file_scope error [{code}]: {message}\n")
    return exit_code


def _read_json_stdin() -> tuple[dict[str, Any] | None, str | None, str | None]:
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES: return None, "input_too_large", f"Input exceeds {MAX_INPUT_BYTES} bytes."
    if not raw.strip(): return None, "empty_input", "Expected JSON object on stdin."
    try: data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc: return None, "invalid_json", f"Malformed JSON: {exc}"
    return (data, None, None) if isinstance(data, dict) else (None, "invalid_schema", "Top-level JSON must be object.")


def _is_sensitive_path(rel_path: str) -> bool:
    parts = [p for p in rel_path.replace("\\", "/").split("/") if p and p != "."]
    return any(p in SENSITIVE_DIRS or p.startswith(".env") for p in parts) or bool(parts and FORBIDDEN_SECRET_RE.search(parts[-1]))


def normalize_repo_path(raw: Any, repo_root: Path | None = None) -> tuple[str | None, str | None, str | None]:
    """Returns (lexical_rel, canonical_rel, error). Rejects escapes/traversals."""
    if not isinstance(raw, str):
        return None, None, "path must be a string"
    if not raw or raw != raw.strip():
        return None, None, f"empty or whitespace-padded path disallowed: {raw!r}"
    if any(ord(c) < 32 for c in raw) or "\\" in raw:
        return None, None, f"control char or backslash disallowed: {raw!r}"
    if raw.startswith("/") or DRIVE_RE.match(raw):
        return None, None, f"absolute path disallowed: {raw!r}"
    if any(ch in raw for ch in ("*", "?", "[", "]")):
        return None, None, f"glob/wildcard disallowed: {raw!r}"

    parts: list[str] = []
    for part in raw.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            return None, None, f"path traversal ('..') disallowed: {raw!r}"
        parts.append(part)
    lexical = "/".join(parts) if parts else "."
    canonical = lexical

    if repo_root is not None:
        root_res = repo_root.resolve()
        cur = root_res
        for part in parts:
            cur = cur / part
            if cur.is_symlink() or cur.exists():
                try:
                    cur.resolve(strict=False).relative_to(root_res)
                except ValueError:
                    return None, None, f"symlink or path escapes repository root: {raw!r}"
        cand = root_res if lexical == "." else (root_res / lexical)
        try:
            rel = cand.resolve(strict=False).relative_to(root_res)
            canonical = "." if str(rel) == "." else str(rel).replace("\\", "/")
        except ValueError:
            return None, None, f"resolved path escapes repository root: {raw!r}"

    return lexical, canonical, None


def path_within_scope(path: str, scope_entries: list[str]) -> bool:
    """POSIX case-sensitive lexical authorization."""
    ci = (os.name == "nt")
    p = path.lower() if ci else path
    for entry in scope_entries:
        e = entry.lower() if ci else entry
        if e == "." or p == e or p.startswith(e + "/"):
            return True
    return False


def find_scope_overlaps(scope_a: list[str], scope_b: list[str]) -> list[dict[str, str]]:
    """Conservative case-insensitive conflict detection on canonical paths."""
    overlaps: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for a in scope_a:
        al = a.lower()
        for b in scope_b:
            bl = b.lower()
            if al == "." or bl == "." or al == bl or al.startswith(bl + "/") or bl.startswith(al + "/"):
                key = (a, b)
                if key not in seen:
                    seen.add(key)
                    reason = "case_insensitive_collision" if (a != b and al == bl) else "overlapping_path_or_parent"
                    overlaps.append({"path_a": a, "path_b": b, "reason": reason})
    return overlaps


def _run_git(repo_root: Path, args: list[str]) -> tuple[int, bytes]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_CONFIG_NOSYSTEM": "1"}
    try:
        p = subprocess.run(["git", "-C", str(repo_root), *GIT_SAFE_FLAGS, *args], capture_output=True, shell=False, timeout=8.0, env=env, check=False)
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError):
        return -1, b""


def _safe_git_snapshot(repo_root: Path) -> tuple[dict[str, tuple[str, str]] | None, dict[str, str] | None]:
    """Aligned subdirectory-safe Git status + index OID map relative to repo_root."""
    root_res = repo_root.resolve()
    rc_top, top_b = _run_git(root_res, ["rev-parse", "--show-toplevel"])
    if rc_top != 0:
        return None, None
    git_top = Path(top_b.decode("utf-8", errors="replace").strip()).resolve()
    is_subdir = (git_top != root_res)
    sub_prefix = ""
    if is_subdir:
        try:
            sub_prefix = str(root_res.relative_to(git_top)).replace("\\", "/") + "/"
        except ValueError:
            return None, None

    rc_st, st_b = _run_git(root_res, ["status", "--porcelain=v1", "-z", "-uall", "--no-renames", "--", "."])
    rc_idx, idx_b = _run_git(root_res, ["ls-files", "--full-name", "--stage", "-z", "--", "."])
    if rc_st != 0 or rc_idx != 0:
        return None, None

    st_map: dict[str, tuple[str, str]] = {}
    tokens = st_b.split(b"\x00")
    i = 0
    while i < len(tokens):
        tok = tokens[i]; i += 1
        if len(tok) < 4: continue
        x, y = chr(tok[0]), chr(tok[1])
        raw_p = tok[3:].decode("utf-8", errors="surrogateescape")
        if x in ("R", "C") and i < len(tokens): i += 1
        if is_subdir:
            if not raw_p.startswith(sub_prefix): continue
            rel = raw_p[len(sub_prefix):]
        else:
            rel = raw_p
        if rel and not rel.startswith("../"):
            st_map[rel] = (x, y)

    idx_raw: dict[str, list[str]] = {}
    for rec in idx_b.split(b"\x00"):
        if not rec or b"\t" not in rec: continue
        meta_b, path_b = rec.split(b"\t", 1)
        mp = meta_b.decode("utf-8", errors="replace").split()
        if len(mp) < 3: continue
        raw_p = path_b.decode("utf-8", errors="surrogateescape")
        if is_subdir:
            if not raw_p.startswith(sub_prefix): continue
            rel = raw_p[len(sub_prefix):]
        else:
            rel = raw_p
        if rel and not rel.startswith("../"):
            idx_raw.setdefault(rel, []).append(f"{mp[0]}:{mp[1]}:{mp[2]}")
    return st_map, {k: ",".join(sorted(v)) for k, v in idx_raw.items()}


def _hash_worktree_file(repo_root: Path, rel: str) -> tuple[str | None, str]:
    if _is_sensitive_path(rel):
        return None, "excluded_sensitive"
    fp = repo_root / rel
    try:
        if fp.is_symlink():
            res = fp.resolve(strict=False)
            try:
                t_rel = str(res.relative_to(repo_root)).replace("\\", "/")
            except ValueError:
                return None, "inaccessible"
            if _is_sensitive_path(t_rel):
                return None, "excluded_sensitive"
            return hashlib.sha256(f"symlink:{os.readlink(fp)}".encode("utf-8", errors="surrogateescape")).hexdigest()[:16], "hashed"
        if not fp.exists():
            return None, "deleted"
        res = fp.resolve(strict=True)
        res.relative_to(repo_root)
        if not res.is_file():
            return None, "inaccessible"
        if res.stat().st_size > MAX_HASH_BYTES:
            return None, "limit_exceeded"
        return hashlib.sha256(res.read_bytes()).hexdigest()[:16], "hashed"
    except (OSError, ValueError):
        return None, "inaccessible"


def evaluate(data: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    repo_root: Path | None = None

    raw_root = data.get("repo_root")
    if raw_root is not None:
        if not isinstance(raw_root, str) or not raw_root.strip():
            errors.append("repo_root must be a non-empty string if provided.")
        else:
            p = Path(raw_root)
            if not p.exists() or not p.is_dir():
                errors.append(f"repo_root does not exist or is not a directory: {raw_root!r}")
            else:
                repo_root = p.resolve()

    # 1. Pairwise task scopes (canonical paths for alias conflict detection)
    raw_scopes = data.get("scopes", data.get("tasks", []))
    normalized_tasks: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    unsafe_parallel: list[str] = []

    if not isinstance(raw_scopes, list):
        errors.append("Field 'scopes' (or 'tasks') must be a list.")
    else:
        for idx, item in enumerate(raw_scopes):
            if not isinstance(item, dict):
                errors.append(f"Scope entry at index {idx} must be an object.")
                continue
            tid = str(item.get("task_id") or f"task-{idx}")
            role = item.get("role", "backend-developer")
            if not isinstance(role, str) or role not in VALID_ROLES:
                errors.append(f"Task {tid!r} has invalid role {role!r}.")
                continue
            is_ro = (role in READ_ONLY_ROLES) or (item.get("read_only") is True)
            raw_paths = item.get("allowed_scope", [])
            if not isinstance(raw_paths, list):
                errors.append(f"Task {tid!r} allowed_scope must be a list.")
                continue
            canon_paths: list[str] = []
            for rp in raw_paths:
                _, canon, err = normalize_repo_path(rp, repo_root)
                if err: errors.append(f"Task {tid!r} invalid scope path: {err}")
                elif canon is not None and canon not in canon_paths: canon_paths.append(canon)
            if not is_ro and not canon_paths:
                unsafe_parallel.append(tid)
                warnings.append(f"Task {tid!r} has empty/unknown write scope.")
            normalized_tasks.append({"task_id": tid, "role": role, "read_only": is_ro, "allowed_scope": canon_paths})

        for i, ta in enumerate(normalized_tasks):
            if ta["read_only"]: continue
            for tb in normalized_tasks[i + 1:]:
                if tb["read_only"]: continue
                if not ta["allowed_scope"] or not tb["allowed_scope"]:
                    conflicts.append({"task_a": ta["task_id"], "task_b": tb["task_id"], "overlaps": [{"path_a": "*", "path_b": "*", "reason": "unknown_write_scope"}]})
                    continue
                ov = find_scope_overlaps(ta["allowed_scope"], tb["allowed_scope"])
                if ov:
                    conflicts.append({"task_a": ta["task_id"], "task_b": tb["task_id"], "overlaps": ov})

    # 2. Verify actual changed files (lexical authorization + live Git reconciliation + index/worktree integrity)
    change_check: dict[str, Any] | None = None
    if "actual_changed" in data or "current_changed" in data:
        role = data.get("role", "backend-developer")
        if not isinstance(role, str) or role not in VALID_ROLES:
            errors.append(f"Invalid role: {role!r}.")
            role = "backend-developer"
        is_ro = (role in READ_ONLY_ROLES) or (data.get("read_only") is True)

        raw_allowed = data.get("allowed_scope", [])
        if not isinstance(raw_allowed, list):
            errors.append("allowed_scope must be a list."); raw_allowed = []
        allowed_lexical: list[str] = []
        for rp in raw_allowed:
            lex, _, err = normalize_repo_path(rp, repo_root)
            if err: errors.append(f"Invalid allowed_scope path: {err}")
            elif lex is not None and lex not in allowed_lexical: allowed_lexical.append(lex)

        raw_changed = data.get("actual_changed", data.get("current_changed"))
        if not isinstance(raw_changed, list):
            errors.append("actual_changed must be a list."); raw_changed = []
        changed_lexical: list[str] = []
        for rp in raw_changed:
            lex, _, err = normalize_repo_path(rp, repo_root)
            if err: errors.append(f"Invalid changed path: {err}")
            elif lex is not None and lex not in changed_lexical: changed_lexical.append(lex)

        baseline = data.get("baseline")
        pre_entries: dict[str, dict[str, Any]] = {}
        baseline_is_git = False
        if isinstance(baseline, dict):
            baseline_is_git = bool(baseline.get("is_git"))
            if baseline.get("truncated_entries") is True or baseline.get("baseline_complete") is False:
                errors.append("Baseline is incomplete or truncated; fail-closed integrity check rejected.")
            if isinstance(baseline.get("entries"), dict):
                for raw_p, meta in baseline["entries"].items():
                    lex, _, err = normalize_repo_path(raw_p, repo_root)
                    if lex and not err and isinstance(meta, dict):
                        pre_entries[lex] = meta
            else:
                fh = baseline.get("file_hashes") if isinstance(baseline.get("file_hashes"), dict) else {}
                for key, st_pair in (("staged_files", ("M", " ")), ("unstaged_files", (" ", "M")), ("untracked_files", ("?", "?"))):
                    for rp in baseline.get(key) or []:
                        lex, _, err = normalize_repo_path(rp, repo_root)
                        if lex and not err and lex not in pre_entries:
                            h = fh.get(lex)
                            pre_entries[lex] = {"index_status": st_pair[0], "worktree_status": st_pair[1], "worktree_hash": h, "coverage": "hashed" if h else "unknown"}

        live_st_map, live_idx_map = _safe_git_snapshot(repo_root) if repo_root is not None else (None, None)
        if baseline_is_git and (repo_root is None or live_st_map is None):
            errors.append("Git-backed baseline verification requires a valid repo_root and live Git status.")

        # Reconcile caller actual_changed with live Git status (B06)
        omitted_live: list[str] = []
        if live_st_map is not None:
            for live_p in sorted(live_st_map.keys()):
                if live_p not in changed_lexical:
                    changed_lexical.append(live_p)
                    omitted_live.append(live_p)
            if omitted_live:
                errors.append(f"actual_changed omitted live Git changes: {omitted_live}")

        changed_set = set(changed_lexical)
        pre_existing_untouched, modified_pre_existing, unverified_pre_existing = [], [], []

        for p, meta in sorted(pre_entries.items()):
            cov = meta.get("coverage", "unknown")
            if p not in changed_set:
                modified_pre_existing.append(p); continue
            if cov != "hashed" or not meta.get("worktree_hash"):
                unverified_pre_existing.append(p); continue
            if live_st_map is not None:
                live_st = live_st_map.get(p)
                base_st = (meta.get("index_status"), meta.get("worktree_status"))
                if live_st is None or (base_st[0] is not None and live_st != base_st):
                    modified_pre_existing.append(p); continue
            if live_idx_map is not None and "index_id" in meta:
                if live_idx_map.get(p) != meta.get("index_id"):
                    modified_pre_existing.append(p); continue
            if repo_root is not None:
                cur_hash, cur_cov = _hash_worktree_file(repo_root, p)
                if cur_cov != "hashed":
                    unverified_pre_existing.append(p); continue
                if cur_hash != meta.get("worktree_hash"):
                    modified_pre_existing.append(p); continue
            pre_existing_untouched.append(p)

        new_changes = sorted(p for p in changed_lexical if p not in pre_entries)
        worker_extra: set[str] = set()
        if isinstance(data.get("worker_modified_files"), list):
            for rp in data["worker_modified_files"]:
                lex, _, err = normalize_repo_path(rp, repo_root)
                if err: errors.append(f"Invalid worker_modified_files path: {err}")
                elif lex is not None: worker_extra.add(lex)

        attributed_changes = sorted(set(new_changes) | set(modified_pre_existing) | worker_extra)
        out_of_scope, policy_violations = [], []

        if modified_pre_existing:
            errors.append(f"Pre-existing baseline files modified/deleted/index-changed: {modified_pre_existing}")
        if unverified_pre_existing:
            errors.append(f"Pre-existing baseline files unverified (fail-closed): {unverified_pre_existing}")

        if is_ro and attributed_changes:
            policy_violations.append(f"Read-only role '{role}' modified files: {attributed_changes}")
            errors.append(f"Policy violation: read-only role '{role}' must not edit files.")
        elif attributed_changes:
            if not allowed_lexical:
                out_of_scope.extend(attributed_changes)
                errors.append(f"Empty allowed_scope does not authorize file modifications: {attributed_changes}")
            else:
                for path in attributed_changes:
                    if not path_within_scope(path, allowed_lexical):
                        out_of_scope.append(path)
                if out_of_scope:
                    errors.append(f"Out-of-scope file modifications detected: {out_of_scope}")

        scope_ok = not (errors or out_of_scope or policy_violations or modified_pre_existing or unverified_pre_existing)
        change_check = {
            "role": role, "read_only": is_ro,
            "pre_existing_files": pre_existing_untouched,
            "modified_pre_existing_files": modified_pre_existing,
            "unverified_pre_existing_files": unverified_pre_existing,
            "omitted_live_git_files": omitted_live,
            "attributed_changes": attributed_changes,
            "out_of_scope_files": out_of_scope,
            "policy_violations": policy_violations,
            "scope_ok": scope_ok,
        }

    ok = len(errors) == 0 and len(conflicts) == 0
    return {
        "ok": ok, "schema_version": SCHEMA_VERSION, "errors": errors, "warnings": warnings,
        "normalized_tasks": normalized_tasks, "conflicts": conflicts,
        "unsafe_parallel_tasks": unsafe_parallel, "change_check": change_check,
    }


def main() -> int:
    data, err_code, err_msg = _read_json_stdin()
    if err_code is not None or data is None:
        return _fail(err_code or "invalid_input", err_msg or "Invalid input.")
    result = evaluate(data)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
