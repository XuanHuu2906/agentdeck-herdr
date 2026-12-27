"""Phase 4.3 — Safe Git & Worktree Management (strictly read-only or non-destructive)."""

from __future__ import annotations

import hashlib
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from .storage import contains_secret

DEFAULT_GIT_POLICY: dict[str, Any] = {
    "auto_commit": False,
    "auto_push": False,
    "auto_merge": False,
    "auto_deploy": False,
    "commit_convention": "conventional",
    "review_before_commit": True,
    "test_before_commit": True,
}

CONVENTIONAL_COMMIT_RE = re.compile(
    r"^(feat|fix|refactor|test|docs|perf|chore)(\([a-z0-9._/-]+\))?: [^\r\n]{3,120}$"
)
READ_ONLY_TASK_TYPES = frozenset({"question", "explanation", "code_review"})
SECRET_FILENAME_PATTERNS = (
    re.compile(r"(^|/)\.env(\..+)?$", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx|jks)$", re.IGNORECASE),
    re.compile(r"(^|/)(id_rsa|id_ed25519|credentials\.json|secrets\.json)$", re.IGNORECASE),
)


def _git(repo: Path, args: list[str], *, timeout_s: float = 10.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, shell=False, timeout=timeout_s, check=False,
    )


def git_inspect(repo: Path) -> dict[str, Any]:
    root_p = _git(repo, ["rev-parse", "--show-toplevel"])
    if root_p.returncode != 0:
        return {"is_git": False, "git_root": None}

    git_root = root_p.stdout.strip()
    branch = _git(repo, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip() or None
    head = _git(repo, ["rev-parse", "--short", "HEAD"]).stdout.strip() or None
    porcelain = _git(repo, ["status", "--porcelain"]).stdout.splitlines()
    changed_files = [line[3:] for line in porcelain if len(line) > 3]
    diff_stat = _git(repo, ["diff", "--stat"]).stdout.strip()

    ahead = behind = None
    ab = _git(repo, ["rev-list", "--left-right", "--count", "@{upstream}...HEAD"])
    if ab.returncode == 0:
        parts = ab.stdout.strip().split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            behind, ahead = int(parts[0]), int(parts[1])

    worktrees = list_worktrees(repo)
    return {
        "is_git": True,
        "git_root": git_root,
        "branch": branch,
        "head": head,
        "uncommitted_count": len(changed_files),
        "changed_files": changed_files[:100],
        "diff_stat": diff_stat,
        "ahead": ahead,
        "behind": behind,
        "worktrees": worktrees,
    }


def list_worktrees(repo: Path) -> list[dict[str, str]]:
    proc = _git(repo, ["worktree", "list", "--porcelain"])
    if proc.returncode != 0:
        return []
    out: list[dict[str, str]] = []
    cur: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        if not line.strip():
            if cur:
                out.append(cur)
                cur = {}
            continue
        if line.startswith("worktree "):
            cur["path"] = line[len("worktree "):].strip()
        elif line.startswith("HEAD "):
            cur["head"] = line[len("HEAD "):].strip()[:10]
        elif line.startswith("branch "):
            cur["branch"] = line[len("branch "):].strip().replace("refs/heads/", "")
    if cur:
        out.append(cur)
    return out


def get_diff_excerpt(repo: Path, *, max_chars: int = 8000) -> str:
    proc = _git(repo, ["diff", "--no-color"])
    if proc.returncode != 0:
        return ""
    text = proc.stdout
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [diff truncated for context budget]"
    return text


def detect_file_conflicts(scope_a: list[str], scope_b: list[str]) -> list[str]:
    """Detects overlapping file scopes between two concurrent Workers."""
    norm_a = {s.strip().strip("/") for s in scope_a if s.strip()}
    norm_b = {s.strip().strip("/") for s in scope_b if s.strip()}
    direct = norm_a & norm_b
    overlaps = set(direct)
    for a in norm_a:
        for b in norm_b:
            if a.startswith(b + "/") or b.startswith(a + "/"):
                overlaps.add(a if len(a) >= len(b) else b)
    return sorted(overlaps)


def create_task_worktree(repo: Path, *, task_id: str, worktree_root: Path | None = None) -> dict[str, Any]:
    """Creates an isolated branch + worktree ONLY when parallel conflicting edits require it.

    Never modifies existing uncommitted changes in the main working tree.
    """
    info = git_inspect(repo)
    if not info.get("is_git"):
        return {"ok": False, "error": "Not a git repository."}
    safe_branch = f"herdr-task-{task_id}".replace(" ", "-").replace("/", "-")
    base = worktree_root or (Path.home() / ".herdr" / "worktrees" / Path(info["git_root"]).name)
    dest = base / safe_branch
    if dest.exists():
        return {"ok": True, "reused": True, "path": str(dest), "branch": safe_branch}
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = _git(repo, ["worktree", "add", "-b", safe_branch, str(dest)])
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip() or proc.stdout.strip()}
    return {"ok": True, "reused": False, "path": str(dest), "branch": safe_branch}


def _file_sha256(path: Path) -> str | None:
    try:
        if path.is_file() and path.stat().st_size <= 2 * 1024 * 1024:
            return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except OSError:
        pass
    return None


def capture_git_baseline(repo: Path) -> dict[str, Any]:
    """Records HEAD, staged, unstaged, and untracked files BEFORE a task runs."""
    info = git_inspect(repo)
    if not info.get("is_git"):
        return {"is_git": False}
    staged = [f for f in _git(repo, ["diff", "--cached", "--name-only"]).stdout.splitlines() if f.strip()]
    unstaged = [f for f in _git(repo, ["diff", "--name-only"]).stdout.splitlines() if f.strip()]
    untracked = [f for f in _git(repo, ["ls-files", "--others", "--exclude-standard"]).stdout.splitlines() if f.strip()]
    file_hashes: dict[str, str | None] = {}
    for rel in sorted(set(staged + unstaged + untracked)):
        file_hashes[rel] = _file_sha256(repo / rel)
    return {
        "is_git": True,
        "captured_ms": int(time.time() * 1000),
        "git_root": info["git_root"],
        "branch": info["branch"],
        "head": info["head"],
        "staged_files": staged,
        "unstaged_files": unstaged,
        "untracked_files": untracked,
        "file_hashes": file_hashes,
    }


def _is_secret_filename(rel: str) -> bool:
    return any(pat.search(rel) for pat in SECRET_FILENAME_PATTERNS)


def _scan_files_for_secrets(repo: Path, rel_files: list[str]) -> list[str]:
    flagged: list[str] = []
    for rel in rel_files:
        if _is_secret_filename(rel):
            flagged.append(f"{rel} (sensitive filename)")
            continue
        fp = repo / rel
        if fp.is_file():
            try:
                content = fp.read_text(encoding="utf-8", errors="ignore")[:200_000]
                if contains_secret(content):
                    flagged.append(f"{rel} (secret pattern in content)")
            except OSError:
                pass
    return flagged


def safe_auto_commit(
    repo: Path,
    *,
    message: str,
    files: list[str],
    baseline: dict[str, Any] | None = None,
    task_type: str | None = None,
    test_status: str = "not_run",
    review_completed: bool = True,
    policy: dict[str, Any] | None = None,
    caller_role: str = "leader",
) -> dict[str, Any]:
    """Code-enforced Auto Local Commit (Manual Push) for Leader only.

    Guarantees:
    - Only Leader can commit; Workers are strictly rejected.
    - Never uses `git add .` or `git add -A`; never pushes; never skips hooks (`--no-verify`);
      never modifies git identity (`user.name`/`user.email`).
    - Preserves pre-existing staged changes using `git commit --only -- <explicit_files>`.
    - Refuses commit if tests failed, review missing, git conflicts exist, secrets found,
      task is read-only (question/explanation/review), or files overlap pre-existing user edits.
    """
    eff = {**DEFAULT_GIT_POLICY, **(policy or {})}

    if caller_role != "leader":
        return {"ok": False, "error_code": "worker_commit_forbidden", "error": "Only Leader is allowed to commit."}
    if not eff.get("auto_commit", True):
        return {"ok": False, "error_code": "auto_commit_disabled", "error": "Auto Local Commit is disabled by project/global policy."}
    if task_type in READ_ONLY_TASK_TYPES:
        return {"ok": False, "error_code": "read_only_task_no_commit", "error": f"No auto-commit for read-only task type '{task_type}'."}

    msg = message.strip()
    if eff.get("commit_convention", "conventional") == "conventional":
        if not CONVENTIONAL_COMMIT_RE.match(msg):
            return {
                "ok": False,
                "error_code": "invalid_commit_message",
                "error": "Commit message must follow Conventional Commits (e.g. 'feat(scope): short summary').",
            }
    elif not msg or "\x00" in msg:
        return {"ok": False, "error_code": "invalid_commit_message", "error": "Commit message cannot be empty."}

    if eff.get("test_before_commit", True) and test_status not in ("passed", "not_applicable"):
        return {
            "ok": False,
            "error_code": "tests_not_passed",
            "error": f"Refusing commit: test_status is '{test_status}' (must be 'passed' or 'not_applicable').",
        }
    if eff.get("review_before_commit", True) and not review_completed:
        return {"ok": False, "error_code": "review_required", "error": "Refusing commit: git diff review has not been completed."}

    info = git_inspect(repo)
    if not info.get("is_git"):
        return {"ok": False, "error_code": "not_a_git_repo", "error": "Directory is not a Git repository."}
    repo_root = Path(info["git_root"]).resolve()

    # Check for unmerged / conflict paths
    conflicts = [c for c in _git(repo_root, ["diff", "--name-only", "--diff-filter=U"]).stdout.splitlines() if c.strip()]
    if conflicts:
        return {"ok": False, "error_code": "git_conflict_detected", "error": f"Unresolved Git conflicts: {conflicts}"}

    # Validate explicit file list (never allow '.', '-A', '--all', or paths outside repo)
    clean_files: list[str] = []
    for raw in files:
        f = raw.strip()
        while f.startswith("./"):
            f = f[2:]
        if not f or f in (".", "-A", "--all", "*") or f.startswith("-") or ".." in Path(f).parts:
            return {"ok": False, "error_code": "invalid_file_target", "error": f"Disallowed file target for commit: {raw!r}"}
        resolved = (repo_root / f).resolve()
        try:
            rel = str(resolved.relative_to(repo_root))
        except ValueError:
            return {"ok": False, "error_code": "path_outside_repo", "error": f"Path escapes repository: {raw!r}"}
        if rel not in clean_files:
            clean_files.append(rel)
    if not clean_files:
        return {"ok": False, "error_code": "no_files_specified", "error": "At least one explicit task file must be specified."}

    # Check overlap against pre-existing user changes captured in baseline
    if baseline and baseline.get("is_git"):
        pre_existing = set(baseline.get("staged_files", [])) | set(baseline.get("unstaged_files", [])) | set(baseline.get("untracked_files", []))
        overlapping = sorted(set(clean_files) & pre_existing)
        if overlapping:
            return {
                "ok": False,
                "error_code": "user_overlap_confirmation_required",
                "error": f"Files overlap pre-existing user changes; manual confirmation required: {overlapping}",
                "overlapping_files": overlapping,
            }

    # Secret scan on all candidate files
    secret_hits = _scan_files_for_secrets(repo_root, clean_files)
    if secret_hits:
        return {
            "ok": False,
            "error_code": "secret_detected",
            "error": f"Refusing commit: potential secrets detected in {secret_hits}",
            "flagged": secret_hits,
        }

    # Check that git identity exists without modifying it
    uname = _git(repo_root, ["config", "user.name"]).stdout.strip()
    uemail = _git(repo_root, ["config", "user.email"]).stdout.strip()
    if not uname or not uemail:
        return {
            "ok": False,
            "error_code": "missing_git_identity",
            "error": "Git user.name or user.email is not configured. Orchestrator will not modify Git identity automatically.",
        }

    # For any brand-new untracked task files, mark intent-to-add (-N) so `git commit --only` can include them
    # WITHOUT touching pre-existing staged changes in the index!
    untracked_now = set(_git(repo_root, ["ls-files", "--others", "--exclude-standard"]).stdout.splitlines())
    new_task_files = [f for f in clean_files if f in untracked_now]
    if new_task_files:
        add_n = _git(repo_root, ["add", "-N", "--", *new_task_files])
        if add_n.returncode != 0:
            return {"ok": False, "error_code": "git_intent_add_failed", "error": add_n.stderr.strip() or add_n.stdout.strip()}

    # Commit ONLY the explicit task files (preserves any pre-existing staged changes in other files!)
    # Never uses --no-verify (respects all Git hooks).
    commit_p = _git(repo_root, ["commit", "--only", "-m", msg, "--", *clean_files], timeout_s=20.0)
    if commit_p.returncode != 0:
        # Roll back intent-to-add if commit failed so we leave index clean
        if new_task_files:
            _git(repo_root, ["reset", "--", *new_task_files])
        return {
            "ok": False,
            "error_code": "git_commit_failed",
            "error": commit_p.stderr.strip() or commit_p.stdout.strip(),
        }

    new_head = _git(repo_root, ["rev-parse", "--short", "HEAD"]).stdout.strip()
    branch = _git(repo_root, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    return {
        "ok": True,
        "commit_hash": new_head,
        "commit_message": msg,
        "branch": branch,
        "files_changed": clean_files,
        "test_status": test_status,
        "pushed": False,
    }
