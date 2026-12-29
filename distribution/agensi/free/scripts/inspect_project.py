#!/usr/bin/env python3
"""Standalone stdlib inspector: hardened Git index/worktree baseline, metadata, staleness."""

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
MAX_INPUT_BYTES, MAX_DEPTH_LIMIT, MAX_FILES_LIMIT = 65536, 5, 1000
MAX_FILE_BYTES_LIMIT, MAX_TOTAL_READ_BYTES, MAX_HASH_BYTES, MAX_BASELINE_ENTRIES = 65536, 524288, 1048576, 500

SENSITIVE_DIRS = frozenset({".ssh", ".aws", ".gnupg", ".kube", ".docker"})
SKIP_DIRS = frozenset({"node_modules", ".git", "target", "dist", "build", ".venv", "venv", "env", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".next", ".nuxt", ".svelte-kit", "checkpoints", "datasets", "data", ".idea", ".gradle", "coverage", ".terraform", ".tox", "vendor"}) | SENSITIVE_DIRS
METADATA_FILES = frozenset({"package.json", "pom.xml", "build.gradle", "build.gradle.kts", "pyproject.toml", "requirements.txt", "setup.py", "Cargo.toml", "go.mod", "Dockerfile", "compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml", "README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "tsconfig.json", "pytest.ini", "jest.config.js", "jest.config.ts", "vitest.config.ts", "Makefile"})
FORBIDDEN_SECRET_RE = re.compile(r"(?i)(?:^\.env(?:\..+)?$|\.(?:pem|key|p12|pfx|jks|kdbx)$|^(?:id_rsa|id_ed25519|credentials\.json|secrets\.json|\.npmrc|\.pypirc|\.netrc)$)")
GIT_SAFE_FLAGS = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "diff.external=", "-c", "core.quotepath=false", "-c", "core.autocrlf=false"]


def _is_int(v: Any) -> bool: return isinstance(v, int) and not isinstance(v, bool)
def _fail(code: str, msg: str, rc: int = 2) -> int:
    sys.stdout.write(json.dumps({"ok": False, "schema_version": SCHEMA_VERSION, "error_code": code, "error": msg}, ensure_ascii=False, indent=2) + "\n")
    sys.stderr.write(f"inspect_project error [{code}]: {msg}\n")
    return rc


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


def _run_git_bytes(repo: Path, args: list[str], timeout_s: float = 8.0) -> tuple[bool, int, bytes, str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_CONFIG_NOSYSTEM": "1"}
    try:
        p = subprocess.run(["git", "-C", str(repo), *GIT_SAFE_FLAGS, *args], capture_output=True, shell=False, timeout=timeout_s, env=env, check=False)
        return True, p.returncode, p.stdout, p.stderr.decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as exc: return False, -1, b"", str(exc)


def _git_str(repo: Path, args: list[str]) -> str | None:
    _, rc, out, _ = _run_git_bytes(repo, args)
    return out.decode("utf-8", errors="replace").strip() if rc == 0 else None


def _hash_baseline_file(root_res: Path, rel: str) -> tuple[str | None, str]:
    if _is_sensitive_path(rel): return None, "excluded_sensitive"
    fp = root_res / rel
    try:
        if fp.is_symlink():
            res = fp.resolve(strict=False)
            try: t_rel = str(res.relative_to(root_res)).replace("\\", "/")
            except ValueError: return None, "inaccessible"
            if _is_sensitive_path(t_rel): return None, "excluded_sensitive"
            return hashlib.sha256(f"symlink:{os.readlink(fp)}".encode("utf-8", errors="surrogateescape")).hexdigest()[:16], "hashed"
        if not fp.exists(): return None, "deleted"
        res = fp.resolve(strict=True); res.relative_to(root_res)
        if not res.is_file(): return None, "inaccessible"
        if res.stat().st_size > MAX_HASH_BYTES: return None, "limit_exceeded"
        return hashlib.sha256(res.read_bytes()).hexdigest()[:16], "hashed"
    except (OSError, ValueError): return None, "inaccessible"


def _git_index_map(root_res: Path, is_subdir: bool, sub_prefix: str) -> tuple[bool, dict[str, str]]:
    _, rc, out_b, _ = _run_git_bytes(root_res, ["ls-files", "--full-name", "--stage", "-z", "--", "."])
    if rc != 0: return False, {}
    raw_map: dict[str, list[str]] = {}
    for rec in out_b.split(b"\x00"):
        if not rec or b"\t" not in rec: continue
        meta_b, path_b = rec.split(b"\t", 1)
        mp = meta_b.decode("utf-8", errors="replace").split()
        if len(mp) < 3: continue
        rp = path_b.decode("utf-8", errors="surrogateescape")
        if is_subdir:
            if not rp.startswith(sub_prefix): continue
            rel = rp[len(sub_prefix):]
        else: rel = rp
        if rel and not rel.startswith("../"):
            raw_map.setdefault(rel, []).append(f"{mp[0]}:{mp[1]}:{mp[2]}")
    return True, {k: ",".join(sorted(v)) for k, v in raw_map.items()}


def inspect_git(repo_root: Path, project_fingerprint: str) -> dict[str, Any]:
    root_res = repo_root.resolve()
    ok_bin, rc, out_b, _ = _run_git_bytes(root_res, ["rev-parse", "--show-toplevel"])
    if not ok_bin: return {"git_available": False, "is_git": False, "note": "git unavailable."}
    if rc != 0: return {"git_available": True, "is_git": False}
    git_top = Path(out_b.decode("utf-8", errors="replace").strip()).resolve()
    is_subdir, sub_prefix = (git_top != root_res), ""
    if is_subdir:
        try: sub_prefix = str(root_res.relative_to(git_top)).replace("\\", "/") + "/"
        except ValueError: return {"git_available": True, "is_git": False, "error": "git_root_outside_boundary"}

    branch = _git_str(root_res, ["rev-parse", "--abbrev-ref", "HEAD"])
    head = _git_str(root_res, ["rev-parse", "--short", "HEAD"])
    head_full = _git_str(root_res, ["rev-parse", "HEAD"])
    _, st_rc, st_b, st_err = _run_git_bytes(root_res, ["status", "--porcelain=v1", "-z", "-uall", "--no-renames", "--", "."])
    _, wt_rc, wt_b, _ = _run_git_bytes(root_res, ["worktree", "list", "--porcelain"])
    idx_ok, index_map = _git_index_map(root_res, is_subdir, sub_prefix)
    if st_rc != 0 or not idx_ok:
        return {"git_available": True, "is_git": True, "error": f"git failed: {st_err.strip() or 'ls-files error'}"}
    staged, unstaged, untracked, unmerged = [], [], [], []
    entries: dict[str, dict[str, Any]] = {}; file_hashes: dict[str, str] = {}; truncated_entries = False

    tokens = st_b.split(b"\x00"); i = 0
    while i < len(tokens):
        tok = tokens[i]; i += 1
        if len(tok) < 4: continue
        x, y, raw_path = chr(tok[0]), chr(tok[1]), tok[3:].decode("utf-8", errors="surrogateescape")
        if x in ("R", "C") and i < len(tokens): i += 1
        if is_subdir:
            if not raw_path.startswith(sub_prefix): continue
            rel = raw_path[len(sub_prefix):]
        else: rel = raw_path
        if not rel or rel.startswith("../"): continue
        if len(entries) >= MAX_BASELINE_ENTRIES: truncated_entries = True; break
        if x == "U" or y == "U" or (x == "A" and y == "A") or (x == "D" and y == "D"): unmerged.append(rel)
        if x == "?" and y == "?": untracked.append(rel)
        else:
            if x not in (" ", "?"): staged.append(rel)
            if y not in (" ", "?"): unstaged.append(rel)
        w_hash, cov = _hash_baseline_file(root_res, rel)
        idx_id = index_map.get(rel)
        if x not in (" ", "?", "D") and idx_id is None: cov = "inaccessible"
        entries[rel] = {"index_status": x, "worktree_status": y, "index_id": idx_id, "worktree_hash": w_hash, "coverage": cov}
        if cov == "hashed" and w_hash is not None: file_hashes[rel] = w_hash

    wt_count = sum(1 for ln in wt_b.decode("utf-8", errors="replace").splitlines() if ln.startswith("worktree ")) if wt_rc == 0 else 1
    unverified_cnt = sum(1 for e in entries.values() if e["coverage"] != "hashed")
    baseline_complete = (not truncated_entries) and (unverified_cnt == 0)
    fp_parts = [project_fingerprint, str(branch or ""), str(head_full or ""), f"complete={baseline_complete}"] + [
        f"{r}|{entries[r]['index_status']}{entries[r]['worktree_status']}|{entries[r]['index_id'] or ''}|{entries[r]['worktree_hash'] or ''}|{entries[r]['coverage']}"
        for r in sorted(entries.keys())
    ]
    workspace_fingerprint = hashlib.sha256("\n".join(fp_parts).encode("utf-8", errors="surrogateescape")).hexdigest()[:24]

    return {
        "git_available": True, "is_git": True, "is_git_subdir": is_subdir, "branch": branch, "head": head, "head_full": head_full,
        "workspace_fingerprint": workspace_fingerprint, "baseline_complete": baseline_complete,
        "staged_files": sorted(set(staged)), "unstaged_files": sorted(set(unstaged)), "untracked_files": sorted(set(untracked)),
        "unmerged_conflicts": sorted(set(unmerged)), "entries": entries, "file_hashes": file_hashes,
        "truncated_entries": truncated_entries, "unverified_entries_count": unverified_cnt,
        "has_dirty_changes": bool(entries), "worktrees_count": wt_count,
    }


def _safe_read_file(path: Path, root_res: Path, max_bytes: int, budget: list[int]) -> str:
    try: rel = str(path.relative_to(root_res)).replace("\\", "/")
    except ValueError: return ""
    if budget[0] <= 0 or _is_sensitive_path(rel) or path.is_symlink(): return ""
    try:
        resolved = path.resolve(strict=True)
        if _is_sensitive_path(str(resolved.relative_to(root_res)).replace("\\", "/")) or not resolved.is_file(): return ""
        with resolved.open("rb") as fh: raw = fh.read(min(max_bytes, budget[0]))
        budget[0] -= len(raw)
        return "" if b"\x00" in raw[:1024] else raw.decode("utf-8", errors="ignore")
    except (OSError, ValueError): return ""


def inspect_metadata(root: Path, max_depth: int, max_files: int, max_bytes: int) -> dict[str, Any]:
    root_res = root.resolve()
    files_seen, truncated, read_budget = 0, False, [MAX_TOTAL_READ_BYTES]
    manifests: list[str] = []
    langs, fws, pms, bts, tcs, lcs, dbs, msgs = set(), set(), set(), set(), set(), set(), set(), set()
    be_d, fe_d, ml_d = set(), set(), set()
    docs: list[str] = []; has_dk = has_cp = False

    def _scan_infra(t: str) -> None:
        lo = t.lower()
        for kw, n in (("postgres", "PostgreSQL"), ("mysql", "MySQL"), ("mariadb", "MySQL"), ("mongo", "MongoDB"), ("redis", "Redis"), ("sqlite", "SQLite")):
            if kw in lo: dbs.add(n)
        if "kafka" in lo: msgs.add("Kafka")
        if "rabbitmq" in lo or "amqp" in lo: msgs.add("RabbitMQ")

    for dirpath, dirnames, filenames in os.walk(root_res, followlinks=False):
        rel_dir = Path(dirpath).relative_to(root_res)
        depth = 0 if str(rel_dir) == "." else len(rel_dir.parts)
        dirnames[:] = [] if depth >= max_depth else [d for d in sorted(dirnames) if d not in SKIP_DIRS and not d.startswith(".env") and not (Path(dirpath) / d).is_symlink()]
        for fn in sorted(filenames):
            files_seen += 1
            if files_seen > max_files: truncated = True; dirnames[:] = []; break
            if fn not in METADATA_FILES or (Path(dirpath) / fn).is_symlink(): continue
            fp = Path(dirpath) / fn
            rel_str = str(fp.relative_to(root_res)).replace("\\", "/")
            if _is_sensitive_path(rel_str): continue
            pr = str(Path(rel_str).parent).replace("\\", "/")
            manifests.append(rel_str)
            if fn in ("README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md"): docs.append(rel_str); continue
            text = _safe_read_file(fp, root_res, max_bytes, read_budget)
            if not text: continue
            _scan_infra(text)
            if fn == "package.json":
                langs.add("JavaScript"); pms.add("npm")
                try: pkg = json.loads(text)
                except json.JSONDecodeError: pkg = {}
                if not isinstance(pkg, dict): pkg = {}
                deps = {**(pkg.get("dependencies") if isinstance(pkg.get("dependencies"), dict) else {}), **(pkg.get("devDependencies") if isinstance(pkg.get("devDependencies"), dict) else {})}
                sc = pkg.get("scripts") if isinstance(pkg.get("scripts"), dict) else {}
                if "typescript" in deps or (fp.parent / "tsconfig.json").exists(): langs.add("TypeScript")
                for k, fw, tgt in (("react", "React", fe_d), ("next", "Next.js", fe_d), ("vue", "Vue", fe_d), ("express", "Express", be_d), ("@nestjs/core", "NestJS", be_d)):
                    if k in deps: fws.add(fw); tgt.add(pr)
                if "test" in sc: tcs.add(f"npm test (in {pr})")
                if "lint" in sc: lcs.add(f"npm run lint (in {pr})")
                if "build" in sc: bts.add("npm build")
            elif fn in ("pyproject.toml", "requirements.txt", "setup.py"):
                langs.add("Python"); pms.add("pip/pyproject"); lo = text.lower()
                if "fastapi" in lo: fws.add("FastAPI"); be_d.add(pr)
                if "django" in lo: fws.add("Django"); be_d.add(pr)
                if any(k in lo for k in ("torch", "tensorflow", "scikit-learn", "transformers")): fws.add("Machine Learning"); ml_d.add(pr)
                if "pytest" in lo or (fp.parent / "pytest.ini").exists(): tcs.add(f"pytest (in {pr})")
            elif fn in ("pom.xml", "build.gradle", "build.gradle.kts"):
                langs.add("Java"); mvn = (fn == "pom.xml"); bts.add("Maven" if mvn else "Gradle"); be_d.add(pr)
                tcs.add(f"{'mvn' if mvn else './gradlew'} test (in {pr})")
            elif fn in ("go.mod", "Cargo.toml"):
                go = (fn == "go.mod"); langs.add("Go" if go else "Rust"); pms.add("go" if go else "cargo")
                (be_d if go else bts).add(pr if go else "Cargo")
                tcs.add(f"{'go test ./...' if go else 'cargo test'} (in {pr})")
            elif fn == "Dockerfile": has_dk = True; bts.add("Docker")
            elif fn in ("compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml"): has_cp = True; bts.add("Docker Compose")
            elif fn == "Makefile" and "test:" in text: tcs.add(f"make test (in {pr})")
        if truncated: break

    if be_d and fe_d: ptype = "fullstack"
    elif ml_d: ptype = "ml"
    elif be_d: ptype = "backend"
    elif fe_d: ptype = "frontend"
    elif langs: ptype = "application"
    else: ptype = "unknown"

    fp_str = root_res.name + "|" + "|".join(sorted(manifests))
    pfp = "proj-" + hashlib.sha256(fp_str.encode("utf-8")).hexdigest()[:12]
    return {
        "project_name": root_res.name, "project_fingerprint": pfp, "project_type": ptype,
        "languages": sorted(langs), "frameworks": sorted(fws), "package_managers": sorted(pms),
        "build_tools": sorted(bts), "test_commands": sorted(tcs), "lint_commands": sorted(lcs),
        "backend_dirs": sorted(be_d), "frontend_dirs": sorted(fe_d), "ml_dirs": sorted(ml_d),
        "databases": sorted(dbs), "messaging": sorted(msgs), "docker": {"dockerfile": has_dk, "compose": has_cp},
        "documentation": sorted(docs), "manifests_inspected": manifests, "scan_truncated": truncated,
    }


def check_session_staleness(session: dict[str, Any], metadata: dict[str, Any], git_info: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    reasons: list[str] = []
    if "recorded_dirty_files" in session:
        rd = session["recorded_dirty_files"]
        if not isinstance(rd, list) or not all(isinstance(x, str) for x in rd):
            return None, "session_summary.recorded_dirty_files must be a list of strings."
    rec_proj_fp = session.get("project_fingerprint")
    if rec_proj_fp and rec_proj_fp != metadata.get("project_fingerprint"):
        reasons.append(f"project_fingerprint_changed ({rec_proj_fp} -> {metadata.get('project_fingerprint')})")
    if not git_info.get("is_git"):
        if session.get("recorded_head") or session.get("recorded_branch") or session.get("recorded_workspace_fingerprint"):
            reasons.append("git_metadata_unavailable_for_revalidation")
        return {"is_stale": bool(reasons), "reasons": reasons}, None
    if git_info.get("truncated_entries") or git_info.get("baseline_complete") is False: reasons.append("incomplete_baseline_coverage")
    if session.get("recorded_baseline_complete") is False: reasons.append("recorded_session_baseline_incomplete")
    rec_head, rec_branch, rec_ws_fp = session.get("recorded_head"), session.get("recorded_branch"), session.get("recorded_workspace_fingerprint")
    if rec_head and rec_head not in (git_info.get("head"), git_info.get("head_full")): reasons.append(f"git_head_changed ({rec_head} -> {git_info.get('head')})")
    if rec_branch and rec_branch != git_info.get("branch"): reasons.append(f"git_branch_changed ({rec_branch} -> {git_info.get('branch')})")
    if rec_ws_fp:
        if rec_ws_fp != git_info.get("workspace_fingerprint"): reasons.append("workspace_fingerprint_changed")
    elif git_info.get("has_dirty_changes"): reasons.append("missing_recorded_workspace_fingerprint_with_dirty_tree")
    if "recorded_dirty_files" in session and set((git_info.get("entries") or {}).keys()) != set(session["recorded_dirty_files"]):
        reasons.append("working_tree_dirty_files_changed")
    return {"is_stale": bool(reasons), "reasons": reasons}, None


def main() -> int:
    data, err_code, err_msg = _read_json_stdin()
    if err_code is not None or data is None: return _fail(err_code or "invalid_input", err_msg or "Invalid input.")
    raw_root = data.get("repo_root")
    if not isinstance(raw_root, str) or not raw_root.strip(): return _fail("missing_repo_root", "Field 'repo_root' required.")
    root = Path(raw_root)
    if not root.exists() or not root.is_dir(): return _fail("invalid_repo_root", f"Invalid repo_root: {raw_root!r}")
    for fn_name, val in (("max_depth", 3), ("max_files", 400), ("max_bytes_per_file", 32768)):
        if not _is_int(data.get(fn_name, val)): return _fail("invalid_parameter", f"Field {fn_name!r} must be an integer.")
    max_depth = min(max(data.get("max_depth", 3), 0), MAX_DEPTH_LIMIT)
    max_files = min(max(data.get("max_files", 400), 1), MAX_FILES_LIMIT)
    max_bytes = min(max(data.get("max_bytes_per_file", 32768), 256), MAX_FILE_BYTES_LIMIT)
    include_git = data.get("include_git", True)
    if not isinstance(include_git, bool): return _fail("invalid_parameter", "Field 'include_git' must be boolean.")
    metadata = inspect_metadata(root, max_depth, max_files, max_bytes)
    git_info = inspect_git(root, metadata["project_fingerprint"]) if include_git else {"git_available": None, "is_git": None, "skipped": True}
    if git_info.get("error"): return _fail("git_inspect_failed", str(git_info["error"]), exit_code=1)
    staleness = None
    if "session_summary" in data and data["session_summary"] is not None:
        if not isinstance(data["session_summary"], dict): return _fail("invalid_parameter", "Field 'session_summary' must be object.")
        staleness, st_err = check_session_staleness(data["session_summary"], metadata, git_info)
        if st_err: return _fail("invalid_session_summary", st_err)
    sys.stdout.write(json.dumps({"ok": True, "schema_version": SCHEMA_VERSION, "metadata": metadata, "git": git_info, "session_staleness": staleness}, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
