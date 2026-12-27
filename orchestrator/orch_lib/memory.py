"""Phase 3.2 & 3.4 — Persistent Project Memory and Project-Specific Configuration."""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path
from typing import Any

from . import paths
from .discovery import discover_project
from .storage import (
    SCHEMA_VERSION,
    atomic_write_json,
    atomic_write_text,
    redact_secrets,
    safe_load_json,
)

PROJECTS_MEM_ROOT = paths.data_dir() / "projects"
MAX_MD_BYTES = 32768
DELEGATION_MODES = ("auto", "leader-only", "delegate-first", "review-only")
IMPL_PROVIDERS = ("auto", "codex", "antigravity")


def stable_project_id(project_path: Path) -> str:
    digest = hashlib.sha256(str(project_path.resolve()).encode("utf-8")).hexdigest()[:10]
    return f"proj-{digest}"


def _git_snapshot(project_path: Path) -> dict[str, Any]:
    def _git(args: list[str]) -> str | None:
        try:
            p = subprocess.run(
                ["git", "-C", str(project_path), *args],
                capture_output=True, text=True, shell=False, timeout=5, check=False,
            )
            return p.stdout.strip() if p.returncode == 0 else None
        except OSError:
            return None

    root = _git(["rev-parse", "--show-toplevel"])
    if not root:
        return {"is_git": False, "git_root": None, "branch": None, "head": None, "dirty_files": [], "worktree": None}
    branch = _git(["rev-parse", "--abbrev-ref", "HEAD"])
    head = _git(["rev-parse", "--short", "HEAD"])
    status_raw = _git(["status", "--porcelain"]) or ""
    dirty = [line[3:] for line in status_raw.splitlines() if len(line) > 3][:50]
    return {
        "is_git": True,
        "git_root": root,
        "branch": branch,
        "head": head,
        "dirty_files": dirty,
        "worktree": str(project_path.resolve()),
    }


def project_memory_dir(project_id: str) -> Path:
    return PROJECTS_MEM_ROOT / project_id


def default_project_config(
    name: str,
    path: Path,
    profile: str = "balanced",
    delegation_mode: str = "auto",
    implementation_provider: str = "auto",
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "project_id": stable_project_id(path),
        "name": name,
        "path": str(path.resolve()),
        "default_leader": "antigravity",
        "preferred_providers": {},
        "default_profile": profile,
        "delegation_mode": delegation_mode if delegation_mode in DELEGATION_MODES else "auto",
        "implementation_provider": implementation_provider if implementation_provider in IMPL_PROVIDERS else "auto",
        "allowed_roles": [
            "leader", "architect", "backend-developer", "frontend-developer",
            "ml-engineer", "code-reviewer", "tester", "devops-engineer",
        ],
        "max_workers": 2,
        "token_efficiency": "balanced",
        "instructions": "",
        "build_command": None,
        "test_command": None,
        "review_requirements": "git_diff_on_medium_and_complex",
        "excluded_dirs": ["node_modules", ".git", "target", "dist", "build", ".venv", "__pycache__"],
        "repositories": [str(path.resolve())],
        "pinned": False,
        "git_policy": {},
        "memory_settings": {"max_md_bytes": MAX_MD_BYTES, "auto_refresh_git": True},
    }


def get_project_delegation_policy(
    name: str,
    path: Path,
    global_cfg: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Returns effective per-project delegation_mode and implementation_provider."""
    ensure_project_memory(name, path, run_discovery=False)
    pid = stable_project_id(path)
    pdir = project_memory_dir(pid)
    pcfg, _ = safe_load_json(pdir / "project.json", {})
    g_mode = (global_cfg or {}).get("default_delegation_mode", "auto")
    if g_mode not in DELEGATION_MODES:
        g_mode = "auto"
    g_impl = ((global_cfg or {}).get("defaults") or {}).get("implementation_provider", "auto")
    if g_impl not in IMPL_PROVIDERS:
        g_impl = "auto"
    p_mode = pcfg.get("delegation_mode")
    p_impl = pcfg.get("implementation_provider")
    return {
        "delegation_mode": p_mode if p_mode in DELEGATION_MODES else g_mode,
        "implementation_provider": p_impl if p_impl in IMPL_PROVIDERS else g_impl,
    }


def set_project_delegation_policy(
    name: str,
    path: Path,
    *,
    delegation_mode: str | None = None,
    implementation_provider: str | None = None,
) -> dict[str, str]:
    """Persists per-project delegation_mode and/or implementation_provider independently."""
    ensure_project_memory(name, path, run_discovery=False)
    pid = stable_project_id(path)
    pdir = project_memory_dir(pid)
    pcfg, _ = safe_load_json(pdir / "project.json", default_project_config(name, path))
    if delegation_mode is not None:
        if delegation_mode not in DELEGATION_MODES:
            raise ValueError(f"Unknown delegation_mode '{delegation_mode}'. Allowed: {', '.join(DELEGATION_MODES)}")
        pcfg["delegation_mode"] = delegation_mode
    if implementation_provider is not None:
        if implementation_provider not in IMPL_PROVIDERS:
            raise ValueError(f"Unknown implementation_provider '{implementation_provider}'. Allowed: {', '.join(IMPL_PROVIDERS)}")
        pcfg["implementation_provider"] = implementation_provider
    atomic_write_json(pdir / "project.json", pcfg)
    return {
        "delegation_mode": pcfg.get("delegation_mode") or "auto",
        "implementation_provider": pcfg.get("implementation_provider") or "auto",
    }


def get_project_git_policy(name: str, path: Path, global_git_policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Returns effective git policy = global defaults merged with per-project overrides."""
    from .git_mgr import DEFAULT_GIT_POLICY
    ensure_project_memory(name, path, run_discovery=False)
    pid = stable_project_id(path)
    pdir = project_memory_dir(pid)
    pcfg, _ = safe_load_json(pdir / "project.json", {})
    eff = dict(DEFAULT_GIT_POLICY)
    if isinstance(global_git_policy, dict):
        eff.update(global_git_policy)
    overrides = pcfg.get("git_policy")
    if isinstance(overrides, dict):
        eff.update({k: v for k, v in overrides.items() if v is not None})
    return eff


def set_project_git_policy(name: str, path: Path, updates: dict[str, Any]) -> dict[str, Any]:
    """Persists per-project git policy overrides without affecting other projects."""
    ensure_project_memory(name, path, run_discovery=False)
    pid = stable_project_id(path)
    pdir = project_memory_dir(pid)
    pcfg, _ = safe_load_json(pdir / "project.json", default_project_config(name, path))
    gp = dict(pcfg.get("git_policy") or {})
    allowed_keys = {
        "auto_commit", "auto_push", "auto_merge", "auto_deploy",
        "commit_convention", "review_before_commit", "test_before_commit",
    }
    for k, v in updates.items():
        if k in allowed_keys and v is not None:
            gp[k] = v
    pcfg["git_policy"] = gp
    atomic_write_json(pdir / "project.json", pcfg)
    return gp


def ensure_project_memory(name: str, path: Path, *, profile: str = "balanced", run_discovery: bool = True) -> dict[str, Any]:
    pid = stable_project_id(path)
    mdir = project_memory_dir(pid)
    mdir.mkdir(parents=True, exist_ok=True)

    proj_cfg, _ = safe_load_json(mdir / "project.json", default_project_config(name, path, profile))
    proj_cfg["name"] = name
    proj_cfg["path"] = str(path.resolve())
    proj_cfg["project_id"] = pid
    atomic_write_json(mdir / "project.json", proj_cfg)

    index_default = {
        "schema_version": SCHEMA_VERSION,
        "project_id": pid,
        "project_name": name,
        "updated_ms": int(time.time() * 1000),
        "git_snapshot": _git_snapshot(path),
        "discovery": None,
        "files": [
            "project.json", "context.md", "architecture.md", "progress.md",
            "decisions.md", "pending-tasks.json", "last-session.md",
            "test-results.json", "memory-index.json",
        ],
    }
    index, _ = safe_load_json(mdir / "memory-index.json", index_default)
    if run_discovery:
        index["discovery"] = discover_project(path, cached=index.get("discovery"))
        index["git_snapshot"] = _git_snapshot(path)
        index["updated_ms"] = int(time.time() * 1000)
        atomic_write_json(mdir / "memory-index.json", index)

    defaults_md = {
        "context.md": f"# Project Context: {name}\n\n- Path: `{path.resolve()}`\n- Type: {(index.get('discovery') or {}).get('project_type', 'unknown')}\n",
        "architecture.md": f"# Architecture: {name}\n\n(No architectural notes recorded yet.)\n",
        "progress.md": f"# Progress: {name}\n\n- Status: Initialized.\n",
        "decisions.md": f"# Decisions: {name}\n\n(No recorded decisions yet.)\n",
        "last-session.md": f"# Last Session: {name}\n\n- Summary: No completed session recorded yet.\n- Next step: Start Leader and assign a task.\n",
    }
    for fname, content in defaults_md.items():
        fpath = mdir / fname
        if not fpath.exists():
            atomic_write_text(fpath, content, max_bytes=MAX_MD_BYTES)

    for jname, jdef in [
        ("pending-tasks.json", {"schema_version": SCHEMA_VERSION, "tasks": []}),
        ("test-results.json", {"schema_version": SCHEMA_VERSION, "results": []}),
    ]:
        jpath = mdir / jname
        if not jpath.exists():
            atomic_write_json(jpath, jdef)

    return index


def memory_status(name: str, path: Path) -> dict[str, Any]:
    pid = stable_project_id(path)
    mdir = project_memory_dir(pid)
    if not mdir.exists():
        return {"exists": False, "project_id": pid, "stale": False}
    index, recovered = safe_load_json(mdir / "memory-index.json", {"schema_version": SCHEMA_VERSION, "project_id": pid})
    live_git = _git_snapshot(path)
    recorded_git = index.get("git_snapshot") or {}
    stale_reasons: list[str] = []
    if live_git.get("head") != recorded_git.get("head"):
        stale_reasons.append(f"git_head_changed ({recorded_git.get('head')} -> {live_git.get('head')})")
    if live_git.get("branch") != recorded_git.get("branch"):
        stale_reasons.append(f"git_branch_changed ({recorded_git.get('branch')} -> {live_git.get('branch')})")
    if set(live_git.get("dirty_files") or []) != set(recorded_git.get("dirty_files") or []):
        stale_reasons.append("uncommitted_files_changed")
    return {
        "exists": True,
        "project_id": pid,
        "memory_dir": str(mdir),
        "recovered_corrupt": recovered,
        "stale": len(stale_reasons) > 0,
        "stale_reasons": stale_reasons,
        "updated_ms": index.get("updated_ms"),
        "live_git": live_git,
        "discovery": index.get("discovery"),
    }


def memory_show(name: str, path: Path) -> dict[str, Any]:
    ensure_project_memory(name, path, run_discovery=False)
    pid = stable_project_id(path)
    mdir = project_memory_dir(pid)
    status = memory_status(name, path)
    pending, _ = safe_load_json(mdir / "pending-tasks.json", {"tasks": []})
    tests, _ = safe_load_json(mdir / "test-results.json", {"results": []})
    proj_cfg, _ = safe_load_json(mdir / "project.json", default_project_config(name, path))
    index, _ = safe_load_json(mdir / "memory-index.json", {})
    return {
        "ok": True,
        "project_id": pid,
        "status": status,
        "project_config": proj_cfg,
        "context": (mdir / "context.md").read_text(encoding="utf-8", errors="ignore"),
        "architecture": (mdir / "architecture.md").read_text(encoding="utf-8", errors="ignore"),
        "progress": (mdir / "progress.md").read_text(encoding="utf-8", errors="ignore"),
        "decisions": (mdir / "decisions.md").read_text(encoding="utf-8", errors="ignore"),
        "last_session": (mdir / "last-session.md").read_text(encoding="utf-8", errors="ignore"),
        "pending_tasks": pending.get("tasks", []),
        "test_results": tests.get("results", [])[-10:],
        "last_commit": index.get("last_commit"),
    }


def memory_update(
    name: str,
    path: Path,
    *,
    last_session: str | None = None,
    progress: str | None = None,
    decision: str | None = None,
    context: str | None = None,
    architecture: str | None = None,
    next_step: str | None = None,
    test_result: dict[str, Any] | None = None,
    last_commit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    index = ensure_project_memory(name, path, run_discovery=False)
    pid = stable_project_id(path)
    mdir = project_memory_dir(pid)

    if last_session is not None or next_step is not None:
        lines = [f"# Last Session: {name}", f"- Updated: {int(time.time())}"]
        if last_session:
            lines.append(f"- Summary: {redact_secrets(last_session)}")
        if next_step:
            lines.append(f"- Next step: {redact_secrets(next_step)}")
        atomic_write_text(mdir / "last-session.md", "\n".join(lines) + "\n", max_bytes=MAX_MD_BYTES)
    if progress is not None:
        atomic_write_text(mdir / "progress.md", f"# Progress: {name}\n\n{redact_secrets(progress)}\n", max_bytes=MAX_MD_BYTES)
    if context is not None:
        atomic_write_text(mdir / "context.md", f"# Project Context: {name}\n\n{redact_secrets(context)}\n", max_bytes=MAX_MD_BYTES)
    if architecture is not None:
        atomic_write_text(mdir / "architecture.md", f"# Architecture: {name}\n\n{redact_secrets(architecture)}\n", max_bytes=MAX_MD_BYTES)
    if decision is not None:
        existing = (mdir / "decisions.md").read_text(encoding="utf-8", errors="ignore").rstrip()
        atomic_write_text(mdir / "decisions.md", f"{existing}\n- [{int(time.time())}] {redact_secrets(decision)}\n", max_bytes=MAX_MD_BYTES)
    if test_result is not None:
        tdata, _ = safe_load_json(mdir / "test-results.json", {"schema_version": SCHEMA_VERSION, "results": []})
        tdata["results"].append({"timestamp_ms": int(time.time() * 1000), **test_result})
        tdata["results"] = tdata["results"][-50:]
        atomic_write_json(mdir / "test-results.json", tdata)

    index["git_snapshot"] = _git_snapshot(path)
    index["updated_ms"] = int(time.time() * 1000)
    if last_commit:
        index["last_commit"] = {
            "commit_hash": last_commit.get("commit_hash"),
            "commit_message": redact_secrets(str(last_commit.get("commit_message") or "")),
            "branch": last_commit.get("branch"),
            "files_changed": list(last_commit.get("files_changed") or [])[:30],
            "test_status": last_commit.get("test_status"),
            "timestamp_ms": index["updated_ms"],
        }
    atomic_write_json(mdir / "memory-index.json", index)
    return {"ok": True, "project_id": pid, "updated_ms": index["updated_ms"], "last_commit": index.get("last_commit")}


def memory_refresh(name: str, path: Path) -> dict[str, Any]:
    index = ensure_project_memory(name, path, run_discovery=True)
    return {"ok": True, "project_id": index["project_id"], "git_snapshot": index["git_snapshot"], "discovery": index["discovery"]}


def memory_compact(name: str, path: Path) -> dict[str, Any]:
    ensure_project_memory(name, path, run_discovery=False)
    pid = stable_project_id(path)
    mdir = project_memory_dir(pid)
    compacted: list[str] = []
    for fname in ("context.md", "architecture.md", "progress.md", "decisions.md", "last-session.md"):
        fpath = mdir / fname
        if fpath.exists():
            lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
            if len(lines) > 80:
                kept = lines[:5] + ["... (older entries compacted) ..."] + lines[-60:]
                atomic_write_text(fpath, "\n".join(kept) + "\n", max_bytes=MAX_MD_BYTES)
                compacted.append(fname)
    return {"ok": True, "project_id": pid, "compacted_files": compacted}


def memory_export(name: str, path: Path) -> dict[str, Any]:
    return {"exported_at_ms": int(time.time() * 1000), **memory_show(name, path)}


def memory_reset(name: str, path: Path, *, confirm: bool = False) -> dict[str, Any]:
    if not confirm:
        return {"ok": False, "error": "Confirmation required: pass --confirm to reset project memory."}
    pid = stable_project_id(path)
    mdir = project_memory_dir(pid)
    if mdir.exists():
        for f in mdir.glob("*.md"):
            f.unlink(missing_ok=True)
        for f in ("pending-tasks.json", "test-results.json", "memory-index.json"):
            (mdir / f).unlink(missing_ok=True)
    ensure_project_memory(name, path, run_discovery=True)
    return {"ok": True, "project_id": pid, "reset": True}
