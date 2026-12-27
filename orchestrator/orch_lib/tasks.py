"""Phase 4.1, 4.2, 4.4 — Autonomous Task Graph, Review/Test/Fix Policy & Context Budgeting."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from . import paths
from .git_mgr import detect_file_conflicts
from .roles import inspect_role
from .storage import SCHEMA_VERSION, atomic_write_json, redact_secrets, safe_load_json

TASKS_FILE = paths.state_dir() / "tasks.json"

TASK_TYPES = (
    "question", "explanation", "small_fix", "feature_implementation",
    "refactoring", "architecture_design", "code_review", "testing",
    "debugging", "devops", "ml_data", "documentation", "project_continuation",
)

COMPLEXITY_LEVELS = ("simple", "medium", "complex", "critical")

TASK_STATES = (
    "pending", "ready", "running", "waiting", "blocked",
    "reviewing", "testing", "completed", "failed", "cancelled", "interrupted",
)

CRITICAL_KEYWORDS = (
    "migration", "migrate", "authentication", "oauth", "login", "đăng nhập",
    "payment", "thanh toán", "billing", "production", "drop table",
    "delete database", "security", "kiến trúc lớn",
)


def classify_task(text: str) -> dict[str, Any]:
    """Deterministic zero-LLM-token task & complexity classifier (Vietnamese + English)."""
    low = text.lower().strip()

    # 1. Task type
    if any(k in low for k in ("tiếp tục", "hôm qua", "continue", "resume", "phase tiếp")):
        ttype = "project_continuation"
    elif any(k in low for k in ("review", "đánh giá code", "kiểm tra diff")):
        ttype = "code_review"
    elif any(k in low for k in ("docker", "compose", "ci/cd", "deploy", "container", "dockerfile")):
        ttype = "devops"
    elif any(k in low for k in ("training", "model", "dataset", "ml", "accuracy", "loss", "inference")):
        ttype = "ml_data"
    elif any(k in low for k in ("triển khai", "bổ sung chức năng", "thêm chức năng", "implement", "tạo tính năng")):
        ttype = "feature_implementation"
    elif any(k in low for k in ("test", "kiểm thử", "unit test", "pytest", "jest", "junit")):
        ttype = "testing"
    elif any(k in low for k in ("lỗi", "bug", "debug", "không chạy", "không gọi được", "fix", "sửa lỗi")):
        ttype = "debugging" if len(low) > 35 else "small_fix"
    elif any(k in low for k in ("kiến trúc", "architect", "thiết kế hệ thống", "design")):
        ttype = "architecture_design"
    elif any(k in low for k in ("refactor", "tái cấu trúc")):
        ttype = "refactoring"
    elif any(k in low for k in ("tài liệu", "readme", "docs", "documentation")):
        ttype = "documentation"
    elif any(k in low for k in ("build",)):
        ttype = "feature_implementation"
    elif any(k in low for k in ("giải thích", "explain", "tại sao là")):
        ttype = "explanation"
    elif low.endswith("?") or any(k in low for k in ("là gì", "how to", "có thể")):
        ttype = "question"
    else:
        ttype = "feature_implementation"

    # 2. Complexity
    if any(k in low for k in CRITICAL_KEYWORDS):
        complexity = "critical"
    elif ttype in ("question", "explanation", "small_fix", "documentation"):
        complexity = "simple"
    elif ttype in ("architecture_design", "refactoring") or ("backend" in low and "frontend" in low):
        complexity = "complex"
    else:
        complexity = "medium"

    # 3. Recommended role (never hardcoding models)
    role_map = {
        "question": "leader",
        "explanation": "leader",
        "small_fix": "leader",
        "documentation": "leader",
        "project_continuation": "leader",
        "architecture_design": "architect",
        "code_review": "code-reviewer",
        "testing": "tester",
        "devops": "devops-engineer",
        "ml_data": "ml-engineer",
    }
    recommended_role = role_map.get(ttype)
    if recommended_role is None:
        if any(k in low for k in ("frontend", "ui", "react", "vue", "css", "giao diện", "component")):
            recommended_role = "frontend-developer"
        elif any(k in low for k in ("backend", "api", "spring", "fastapi", "database", "sql", "service")):
            recommended_role = "backend-developer"
        else:
            recommended_role = "leader" if complexity == "simple" else "backend-developer"

    # 4. Review & delegation recommendation
    needs_worker = complexity in ("medium", "complex", "critical") and recommended_role != "leader"
    review_policy = "leader_self_review" if complexity == "simple" else (
        "independent_reviewer_preferred" if complexity in ("complex", "critical") else "leader_or_optional_reviewer"
    )
    role_info = inspect_role(recommended_role) or {}
    return {
        "task_type": ttype,
        "complexity": complexity,
        "recommended_role": recommended_role,
        "preferred_provider": role_info.get("preferred_provider", "antigravity"),
        "needs_worker": needs_worker,
        "requires_confirmation_if_risky": complexity == "critical",
        "review_policy": review_policy,
    }


def _load_tasks_doc() -> dict[str, Any]:
    doc, _ = safe_load_json(TASKS_FILE, {"schema_version": SCHEMA_VERSION, "tasks": {}})
    doc.setdefault("tasks", {})
    return doc


def _has_cycle(tasks: dict[str, dict[str, Any]], start_id: str, deps: list[str]) -> bool:
    adj: dict[str, list[str]] = {tid: list(t.get("dependencies") or []) for tid, t in tasks.items()}
    adj[start_id] = list(deps)
    visited: set[str] = set()
    stack: set[str] = set()

    def dfs(node: str) -> bool:
        visited.add(node)
        stack.add(node)
        for nxt in adj.get(node, []):
            if nxt in stack:
                return True
            if nxt not in visited and dfs(nxt):
                return True
        stack.remove(node)
        return False

    return dfs(start_id)


def create_task(
    *,
    project_id: str,
    title: str,
    description: str,
    task_id: str | None = None,
    parent_task: str | None = None,
    role: str | None = None,
    provider: str | None = None,
    dependencies: list[str] | None = None,
    acceptance_criteria: list[str] | None = None,
    allowed_scope: list[str] | None = None,
    expected_output: str = "Verified change + targeted test output",
    priority: str = "normal",
    max_retries: int = 2,
) -> dict[str, Any]:
    doc = _load_tasks_doc()
    tasks = doc["tasks"]
    tid = task_id or f"task-{int(time.time() * 1000)}"
    if tid in tasks:
        raise ValueError(f"Duplicate task_id: {tid}")

    deps = list(dependencies or [])
    for d in deps:
        if d not in tasks:
            raise ValueError(f"Unknown dependency task_id: {d}")
    if _has_cycle(tasks, tid, deps):
        raise ValueError(f"Dependency cycle detected for task {tid}.")

    cls = classify_task(f"{title} {description}")
    assigned_role = role or cls["recommended_role"]
    rinfo = inspect_role(assigned_role)
    if not rinfo or not rinfo.get("enabled", True):
        raise ValueError(f"Role '{assigned_role}' is unknown or disabled.")

    chosen_provider = provider or rinfo.get("preferred_provider", "antigravity")
    if chosen_provider not in ("antigravity", "codex"):
        raise ValueError(f"Unsupported or unauthenticated provider: {chosen_provider}")

    scope = list(allowed_scope or [])
    # Check file overlap against currently running tasks in the same project
    if scope:
        for other in tasks.values():
            if other.get("project_id") == project_id and other.get("status") == "running":
                overlaps = detect_file_conflicts(scope, other.get("allowed_scope") or [])
                if overlaps:
                    raise ValueError(
                        f"Overlapping file scope with running task {other['task_id']}: {', '.join(overlaps)}"
                    )

    now_ms = int(time.time() * 1000)
    deps_met = all(tasks[d]["status"] == "completed" for d in deps)
    rec = {
        "task_id": tid,
        "project_id": project_id,
        "parent_task": parent_task,
        "title": redact_secrets(title.strip()),
        "description": redact_secrets(description.strip()),
        "task_type": cls["task_type"],
        "complexity": cls["complexity"],
        "assigned_role": assigned_role,
        "provider": chosen_provider,
        "dependencies": deps,
        "acceptance_criteria": acceptance_criteria or ["Requirement met within scope", "Targeted tests verified"],
        "allowed_scope": scope,
        "expected_output": expected_output,
        "status": "ready" if deps_met else "pending",
        "priority": priority,
        "retry_count": 0,
        "max_retries": max_retries,
        "failed_approaches": [],
        "test_status": "not_run",
        "review_status": "not_needed" if cls["complexity"] == "simple" else "pending",
        "assigned_worker": None,
        "created_ms": now_ms,
        "updated_ms": now_ms,
        "result_summary": None,
    }
    tasks[tid] = rec
    atomic_write_json(TASKS_FILE, doc)
    return rec


def list_tasks(*, project_id: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
    tasks = list(_load_tasks_doc()["tasks"].values())
    if project_id:
        tasks = [t for t in tasks if t.get("project_id") == project_id]
    if status:
        tasks = [t for t in tasks if t.get("status") == status]
    tasks.sort(key=lambda t: t.get("created_ms", 0), reverse=True)
    return tasks


def update_task(
    task_id: str,
    *,
    status: str | None = None,
    result_summary: str | None = None,
    test_status: str | None = None,
    review_status: str | None = None,
    assigned_worker: str | None = None,
    record_retry_reason: str | None = None,
) -> dict[str, Any]:
    doc = _load_tasks_doc()
    tasks = doc["tasks"]
    rec = tasks.get(task_id)
    if not rec:
        raise ValueError(f"Unknown task_id: {task_id}")

    if status is not None:
        if status not in TASK_STATES:
            raise ValueError(f"Invalid task status: {status}")
        if status == "running":
            unmet = [d for d in rec.get("dependencies", []) if tasks.get(d, {}).get("status") != "completed"]
            if unmet:
                raise ValueError(f"Cannot run task {task_id}: unmet dependencies {unmet}")
        if status == "completed":
            # Prevent false completion: require verified test_status or explicit N/A for non-code tasks
            ts = test_status or rec.get("test_status")
            if ts not in ("passed", "not_applicable"):
                raise ValueError(
                    f"Definition of Done not satisfied: cannot mark {task_id} completed with test_status={ts}."
                )
        rec["status"] = status

    if record_retry_reason:
        if rec["retry_count"] >= rec.get("max_retries", 2):
            rec["status"] = "failed"
            raise ValueError(f"Retry limit reached ({rec['retry_count']}/{rec.get('max_retries', 2)}) for {task_id}.")
        if record_retry_reason in rec.get("failed_approaches", []):
            raise ValueError(f"Refusing to repeat previously failed fix approach: {record_retry_reason}")
        rec["retry_count"] += 1
        rec.setdefault("failed_approaches", []).append(record_retry_reason)

    if result_summary is not None:
        rec["result_summary"] = redact_secrets(result_summary)
    if test_status is not None:
        rec["test_status"] = test_status
    if review_status is not None:
        rec["review_status"] = review_status
    if assigned_worker is not None:
        rec["assigned_worker"] = assigned_worker

    rec["updated_ms"] = int(time.time() * 1000)

    # Promote dependent pending tasks to ready when all dependencies complete
    if rec["status"] == "completed":
        for other in tasks.values():
            if other["status"] == "pending" and task_id in other.get("dependencies", []):
                if all(tasks.get(d, {}).get("status") == "completed" for d in other.get("dependencies", [])):
                    other["status"] = "ready"
                    other["updated_ms"] = rec["updated_ms"]

    atomic_write_json(TASKS_FILE, doc)
    return rec


def next_ready_tasks(project_id: str | None = None) -> list[dict[str, Any]]:
    return list_tasks(project_id=project_id, status="ready")
