#!/usr/bin/env python3
"""Standalone stdlib DAG, snapshot invariant, budget, and ready-queue validator."""

from __future__ import annotations

import json
import re
import sys
from typing import Any

SCHEMA_VERSION = "1.2"
MAX_INPUT_BYTES = 262144
MAX_TASKS = 200

VALID_ROLES = frozenset({
    "leader", "architect", "backend-developer", "frontend-developer",
    "ml-engineer", "code-reviewer", "tester", "devops-engineer",
})
READ_ONLY_ROLES = frozenset({"architect", "code-reviewer"})
VALID_STATES = frozenset({
    "pending", "ready", "running", "reviewing", "testing",
    "completed", "blocked", "failed", "cancelled", "interrupted",
})
ACTIVE_STATES = frozenset({"running", "reviewing", "testing"})
BLOCKING_DEP_STATES = frozenset({"failed", "blocked", "cancelled", "interrupted"})

LEGAL_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"ready", "blocked", "cancelled"}),
    "ready": frozenset({"running", "blocked", "cancelled"}),
    "running": frozenset({"reviewing", "testing", "completed", "blocked", "failed", "interrupted", "cancelled"}),
    "reviewing": frozenset({"testing", "completed", "running", "blocked", "failed", "interrupted", "cancelled"}),
    "testing": frozenset({"reviewing", "completed", "running", "blocked", "failed", "interrupted", "cancelled"}),
    "blocked": frozenset({"ready", "pending", "cancelled", "failed"}),
    "interrupted": frozenset({"ready", "running", "cancelled", "failed"}),
    "completed": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}

PROFILES: dict[str, dict[str, Any]] = {
    "eco": {"n": 0, "o": 0}, "balanced": {"n": 1, "o": 1},
    "performance": {"n": 2, "o": 2}, "deep-review": {"n": 2, "o": 3},
}
DELEGATION_MODES = frozenset({"auto", "leader-only", "delegate-first", "review-only"})
CAPABILITY_VALUES = frozenset({"supported", "unsupported", "unknown"})
PRIORITY_ORDER = {"critical": 0, "high": 1, "normal": 2, "low": 3}
DRIVE_RE = re.compile(r"^[A-Za-z]:")


def _is_int(v: Any) -> bool: return isinstance(v, int) and not isinstance(v, bool)
def _fail(code: str, msg: str, rc: int = 2) -> int:
    sys.stdout.write(json.dumps({"ok": False, "schema_version": SCHEMA_VERSION, "error_code": code, "error": msg}, ensure_ascii=False, indent=2) + "\n")
    sys.stderr.write(f"validate_task_graph error [{code}]: {msg}\n")
    return rc


def _read_json_stdin() -> tuple[dict[str, Any] | None, str | None, str | None]:
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES: return None, "input_too_large", f"Input exceeds {MAX_INPUT_BYTES} bytes."
    if not raw.strip(): return None, "empty_input", "Expected JSON object on stdin."
    try: data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc: return None, "invalid_json", f"Malformed JSON: {exc}"
    return (data, None, None) if isinstance(data, dict) else (None, "invalid_schema", "Top-level JSON must be object.")


def _normalize_scope_path(raw: Any) -> tuple[str | None, str | None]:
    if not isinstance(raw, str) or not raw or raw != raw.strip(): return None, f"empty/padded scope path: {raw!r}"
    if any(ord(c) < 32 for c in raw) or "\\" in raw: return None, f"control char/backslash disallowed: {raw!r}"
    if raw.startswith("/") or DRIVE_RE.match(raw): return None, f"absolute path disallowed: {raw!r}"
    if any(ch in raw for ch in ("*", "?", "[", "]")): return None, f"wildcard disallowed: {raw!r}"
    parts: list[str] = []
    for part in raw.split("/"):
        if part in ("", "."): continue
        if part == "..": return None, f"parent traversal disallowed: {raw!r}"
        parts.append(part)
    return ("/".join(parts) if parts else "."), None


def _scopes_overlap(scope_a: list[str], scope_b: list[str]) -> list[str]:
    overlaps: set[str] = set()
    for a in scope_a:
        al = a.lower()
        for b in scope_b:
            bl = b.lower()
            if al == "." or bl == "." or al == bl or al.startswith(bl + "/") or bl.startswith(al + "/"):
                overlaps.add(a if len(a) >= len(b) else b)
    return sorted(overlaps)


def _find_cycle(adj: dict[str, list[str]]) -> list[str] | None:
    color: dict[str, int] = {node: 0 for node in adj}
    parent: dict[str, str | None] = {}

    def dfs(u: str) -> list[str] | None:
        color[u] = 1
        for v in adj.get(u, []):
            if v not in color: continue
            if color[v] == 1:
                cycle, cur = [v, u], parent.get(u)
                while cur is not None and cur != v: cycle.append(cur); cur = parent.get(cur)
                cycle.append(v); cycle.reverse(); return cycle
            if color[v] == 0:
                parent[v] = u
                found = dfs(v)
                if found: return found
        color[u] = 2
        return None
    for node in sorted(adj.keys()):
        if color[node] == 0:
            found = dfs(node)
            if found: return found
    return None


def compute_budget(data: dict[str, Any]) -> tuple[dict[str, Any], list[str], list[str]]:
    errors: list[str] = []
    conflicts: list[str] = []

    profile = data.get("profile", "balanced")
    if not isinstance(profile, str) or profile not in PROFILES:
        errors.append(f"Unknown execution profile: {profile!r}.")
        profile = "balanced"

    mode = data.get("delegation_mode", "auto")
    if not isinstance(mode, str) or mode not in DELEGATION_MODES:
        errors.append(f"Unknown delegation_mode: {mode!r}.")
        mode = "auto"

    host_caps = data.get("host_capabilities", {})
    if not isinstance(host_caps, dict):
        errors.append("host_capabilities must be an object.")
        host_caps = {}

    user_policy = data.get("user_policy", {})
    if not isinstance(user_policy, dict):
        errors.append("user_policy must be an object.")
        user_policy = {}

    native_deleg = host_caps.get("native_delegation", "unknown")
    if not isinstance(native_deleg, str) or native_deleg not in CAPABILITY_VALUES:
        errors.append(f"Invalid host_capabilities.native_delegation: {native_deleg!r}")
        native_deleg = "unknown"

    edit_ws = host_caps.get("edit_workspace", "unknown")
    terminal = host_caps.get("terminal", "unknown")
    for k, v in (("edit_workspace", edit_ws), ("terminal", terminal)):
        if not isinstance(v, str) or v not in CAPABILITY_VALUES:
            errors.append(f"Invalid host_capabilities.{k}: {v!r}")

    prof_spec = PROFILES[profile]
    raw_override = user_policy.get("allow_deep_review_override", False)
    if not isinstance(raw_override, bool):
        errors.append("user_policy.allow_deep_review_override must be a boolean.")
        raw_override = False
    raw_explicit = user_policy.get("explicit_deep_review_approved", raw_override)
    if not isinstance(raw_explicit, bool):
        errors.append("user_policy.explicit_deep_review_approved must be a boolean.")
        raw_explicit = False

    if profile == "deep-review" and not raw_explicit:
        conflicts.append("Profile 'deep-review' requires explicit_deep_review_approved=true; effective_profile downgraded to 'balanced' (cap 1).")
        effective_profile = "balanced"
        profile_nominal_cap = 1
    else:
        effective_profile = profile
        profile_nominal_cap = prof_spec["o"] if (profile == "deep-review" and raw_explicit and raw_override) else prof_spec["n"]

    raw_host_cap = host_caps.get("max_concurrent_workers")
    if raw_host_cap is not None and (not _is_int(raw_host_cap) or raw_host_cap < 0):
        errors.append("host_capabilities.max_concurrent_workers must be a non-negative integer.")
        raw_host_cap = 0
    host_cap = 0 if native_deleg != "supported" else (raw_host_cap if raw_host_cap is not None else 1)

    raw_user_cap = user_policy.get("max_workers")
    if raw_user_cap is not None and (not _is_int(raw_user_cap) or raw_user_cap < 0):
        errors.append("user_policy.max_workers must be a non-negative integer.")
        raw_user_cap = 0
    user_cap = raw_user_cap if raw_user_cap is not None else profile_nominal_cap
    mode_cap = 0 if mode == "leader-only" else profile_nominal_cap
    effective_cap = min(profile_nominal_cap, host_cap, user_cap, mode_cap)

    if profile == "eco" and mode in ("delegate-first", "review-only"):
        conflicts.append(f"Profile 'eco' forbids workers while delegation_mode='{mode}' requires delegation; blocking silent edits.")
    if mode in ("delegate-first", "review-only") and native_deleg != "supported":
        conflicts.append(f"delegation_mode='{mode}' requires native delegation, but host native_delegation='{native_deleg}'; use plan-only or approve mode change.")
    if effective_cap < profile_nominal_cap:
        conflicts.append(f"Effective worker cap ({effective_cap}) < profile '{profile}' cap ({profile_nominal_cap}) (host={host_cap}, user={user_cap}, mode={mode_cap}).")

    if edit_ws != "supported" or (mode in ("delegate-first", "review-only") and effective_cap == 0):
        execution_mode = "plan-only"
    elif effective_cap > 0 and native_deleg == "supported":
        execution_mode = "native-delegation"
    else:
        execution_mode = "sequential"

    budget = {
        "profile": profile, "effective_profile": effective_profile, "delegation_mode": mode, "execution_mode": execution_mode,
        "native_delegation": native_deleg, "edit_workspace": edit_ws, "terminal": terminal,
        "profile_nominal_cap": profile_nominal_cap, "host_cap": host_cap, "user_cap": user_cap,
        "mode_cap": mode_cap, "effective_worker_cap": effective_cap, "workers_allowed": effective_cap > 0,
        "silent_direct_edit_blocked": mode in ("delegate-first", "review-only") and effective_cap == 0,
    }
    return budget, errors, conflicts


def validate_graph(data: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    budget, budget_errors, policy_conflicts = compute_budget(data)
    errors.extend(budget_errors)

    raw_tasks = data.get("tasks")
    if not isinstance(raw_tasks, list) or len(raw_tasks) > MAX_TASKS:
        errors.append("Field 'tasks' must be a list." if not isinstance(raw_tasks, list) else f"Task count ({len(raw_tasks)}) exceeds maximum {MAX_TASKS}.")
        return {
            "ok": False, "schema_version": SCHEMA_VERSION, "errors": errors, "warnings": warnings,
            "policy_conflicts": policy_conflicts, "budget": budget, "dispatchable_tasks": [],
        }

    tasks_by_id: dict[str, dict[str, Any]] = {}
    norm_scopes: dict[str, list[str]] = {}
    adj: dict[str, list[str]] = {}

    for idx, t in enumerate(raw_tasks):
        if not isinstance(t, dict):
            errors.append(f"Task at index {idx} must be an object.")
            continue
        tid = t.get("task_id")
        if not isinstance(tid, str) or not tid.strip():
            errors.append(f"Task at index {idx} has missing or empty task_id.")
            continue
        tid = tid.strip()
        if tid in tasks_by_id:
            errors.append(f"Duplicate task_id: {tid!r}")
            continue
        tasks_by_id[tid] = t

        role = t.get("role", "backend-developer")
        if not isinstance(role, str) or role not in VALID_ROLES:
            errors.append(f"Task {tid!r} has invalid role {role!r}.")

        status = t.get("status", "pending")
        if not isinstance(status, str) or status not in VALID_STATES:
            errors.append(f"Task {tid!r} has invalid status {status!r}.")

        deps = t.get("dependencies", [])
        if not isinstance(deps, list) or not all(isinstance(d, str) and d.strip() for d in deps):
            errors.append(f"Task {tid!r} dependencies must be a list of non-empty strings.")
            deps = []
        if tid in deps:
            errors.append(f"Task {tid!r} cannot depend on itself.")
        adj[tid] = [d.strip() for d in deps]

        raw_scope = t.get("allowed_scope", [])
        if not isinstance(raw_scope, list):
            errors.append(f"Task {tid!r} allowed_scope must be a list of repo-relative paths.")
            norm_scopes[tid] = []
        else:
            cleaned_scope: list[str] = []
            for entry in raw_scope:
                norm, err = _normalize_scope_path(entry)
                if err:
                    errors.append(f"Task {tid!r} invalid scope entry: {err}")
                elif norm is not None and norm not in cleaned_scope:
                    cleaned_scope.append(norm)
            norm_scopes[tid] = cleaned_scope

    for tid, deps in adj.items():
        for d in deps:
            if d not in tasks_by_id:
                errors.append(f"Task {tid!r} references unknown dependency {d!r}.")

    cycle_path = _find_cycle(adj) if not errors else None
    if cycle_path:
        errors.append(f"Dependency cycle detected: {' -> '.join(cycle_path)}")

    # Validate proposed transitions and project resulting state atomically (B08)
    projected_status: dict[str, str] = {tid: str(t.get("status", "pending")) for tid, t in tasks_by_id.items()}
    transitions = data.get("proposed_transitions", [])
    if not isinstance(transitions, list):
        errors.append("proposed_transitions must be a list.")
        transitions = []
    for tr in transitions:
        if not isinstance(tr, dict):
            errors.append("Each proposed_transition must be an object."); continue
        tid, to_status = tr.get("task_id"), tr.get("to_status")
        if tid not in tasks_by_id: errors.append(f"Unknown transition task_id {tid!r}."); continue
        if to_status not in VALID_STATES: errors.append(f"Invalid target status {to_status!r} for {tid!r}."); continue
        cur_status = projected_status[tid]
        if to_status != cur_status and to_status not in LEGAL_TRANSITIONS.get(cur_status, frozenset()):
            errors.append(f"Illegal transition for {tid!r}: {cur_status!r} -> {to_status!r}.")
        if to_status in ACTIVE_STATES:
            unmet = [d for d in adj.get(tid, []) if projected_status.get(d) != "completed"]
            if unmet: errors.append(f"Cannot start {tid!r}: unmet dependencies {unmet}.")
        projected_status[tid] = to_status

    def _check_active_invariants(st_map: dict[str, str], label: str) -> list[str]:
        act = [tid for tid, st in st_map.items() if st in ACTIVE_STATES]
        for tid in act:
            unmet = [d for d in adj.get(tid, []) if st_map.get(d) != "completed"]
            if unmet: errors.append(f"{label} active task {tid!r} has unmet dependencies {unmet}.")
        max_act = budget["effective_worker_cap"] if budget["execution_mode"] == "native-delegation" else (1 if budget["execution_mode"] == "sequential" else 0)
        if len(act) > max_act: errors.append(f"{label} {len(act)} active tasks exceed limit ({max_act}) for '{budget['execution_mode']}'.")
        for i, ta in enumerate(act):
            if tasks_by_id[ta].get("role") in READ_ONLY_ROLES: continue
            for tb in act[i + 1:]:
                if tasks_by_id[tb].get("role") in READ_ONLY_ROLES: continue
                sa, sb = norm_scopes.get(ta, []), norm_scopes.get(tb, [])
                if not sa or not sb: errors.append(f"{label} active writable tasks {ta!r}/{tb!r} lack scope.")
                else:
                    ov = _scopes_overlap(sa, sb)
                    if ov: errors.append(f"{label} active tasks {ta!r}/{tb!r} overlap scopes: {ov}")
        return act

    active_ids = _check_active_invariants({tid: str(t.get("status", "pending")) for tid, t in tasks_by_id.items()}, "Current")
    if transitions:
        _check_active_invariants(projected_status, "Projected")
    active_count = len(active_ids)

    ready_tasks: list[str] = []
    blocked_tasks: list[dict[str, Any]] = []
    for tid, t in tasks_by_id.items():
        if t.get("status", "pending") not in ("pending", "ready"):
            continue
        deps = adj.get(tid, [])
        failed_deps = [d for d in deps if tasks_by_id.get(d, {}).get("status") in BLOCKING_DEP_STATES]
        if failed_deps:
            blocked_tasks.append({"task_id": tid, "reason": "upstream_dependency_failed_or_blocked", "dependencies": failed_deps})
            continue
        if all(tasks_by_id.get(d, {}).get("status") == "completed" for d in deps):
            ready_tasks.append(tid)

    ready_tasks.sort(key=lambda tid: (PRIORITY_ORDER.get(str(tasks_by_id[tid].get("priority", "normal")).lower(), 2), tid))

    # Fail-closed: NEVER return dispatchable tasks when graph or snapshot has errors
    dispatchable: list[dict[str, Any]] = []
    skipped_dispatch: list[dict[str, Any]] = []
    if errors:
        skipped_dispatch.extend({"task_id": tid, "reason": "graph_or_snapshot_validation_failed"} for tid in ready_tasks)
    elif budget["execution_mode"] == "plan-only":
        skipped_dispatch.extend({"task_id": tid, "reason": "execution_mode_is_plan_only"} for tid in ready_tasks)
    elif budget["execution_mode"] == "sequential":
        if active_count > 0:
            skipped_dispatch.extend({"task_id": tid, "reason": "sequential_task_already_active"} for tid in ready_tasks)
        else:
            for tid in ready_tasks:
                role = tasks_by_id[tid].get("role", "backend-developer")
                is_ro = role in READ_ONLY_ROLES
                if not is_ro and not norm_scopes.get(tid, []):
                    skipped_dispatch.append({"task_id": tid, "reason": "empty_write_scope_requires_explicit_scope"})
                    warnings.append(f"Task {tid!r} requires explicit allowed_scope.")
                elif not dispatchable:
                    dispatchable.append({"task_id": tid, "role": role, "mode": "sequential_lens", "read_only": is_ro})
                else:
                    skipped_dispatch.append({"task_id": tid, "reason": "sequential_mode_one_at_a_time"})
    else:
        slots = max(0, budget["effective_worker_cap"] - active_count)
        occupied: list[tuple[str, list[str]]] = [(aid, norm_scopes.get(aid, [])) for aid in active_ids if tasks_by_id[aid].get("role") not in READ_ONLY_ROLES]
        writable_count = len(occupied)
        for tid in ready_tasks:
            if len(dispatchable) >= slots: skipped_dispatch.append({"task_id": tid, "reason": "effective_worker_cap_reached"}); continue
            role = tasks_by_id[tid].get("role", "backend-developer")
            is_ro, scope = (role in READ_ONLY_ROLES), norm_scopes.get(tid, [])
            if not is_ro and not scope:
                skipped_dispatch.append({"task_id": tid, "reason": "empty_write_scope_requires_explicit_scope"})
                warnings.append(f"Task {tid!r} requires explicit allowed_scope."); continue
            if not is_ro and scope:
                cw = next((oid for oid, osc in occupied if not osc or _scopes_overlap(scope, osc)), None)
                if cw: skipped_dispatch.append({"task_id": tid, "reason": f"write_scope_conflict_with_{cw}"}); continue
            dispatchable.append({"task_id": tid, "role": role, "mode": "native_worker", "read_only": is_ro})
            if not is_ro: occupied.append((tid, scope)); writable_count += 1

    return {
        "ok": len(errors) == 0, "schema_version": SCHEMA_VERSION, "errors": errors,
        "warnings": warnings, "policy_conflicts": policy_conflicts, "cycle_path": cycle_path,
        "budget": budget, "active_tasks": active_ids, "ready_tasks": ready_tasks,
        "dispatchable_tasks": dispatchable, "skipped_dispatch": skipped_dispatch, "blocked_tasks": blocked_tasks,
    }


def main() -> int:
    data, err_code, err_msg = _read_json_stdin()
    if err_code is not None or data is None:
        return _fail(err_code or "invalid_input", err_msg or "Invalid input.")
    result = validate_graph(data)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
