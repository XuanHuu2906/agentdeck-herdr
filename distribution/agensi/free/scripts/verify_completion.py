#!/usr/bin/env python3
"""Standalone stdlib completion evidence gate and bounded retry evaluator."""

from __future__ import annotations

import json
import re
import sys
from typing import Any

SCHEMA_VERSION = "1.2"
MAX_INPUT_BYTES = 262144
DEFAULT_MAX_RETRIES = 2
MAX_OVERRIDE_RETRIES = 5

VALID_ROLES = frozenset({
    "leader", "architect", "backend-developer", "frontend-developer",
    "ml-engineer", "code-reviewer", "tester", "devops-engineer",
})
READ_ONLY_ROLES = frozenset({"architect", "code-reviewer"})
VALID_COMPLEXITIES = frozenset({"simple", "medium", "complex", "critical"})
NON_CODE_TASK_TYPES = frozenset({"question", "explanation", "documentation", "architecture_design", "code_review"})
VALID_TEST_STATUSES = frozenset({"passed", "failed", "not_run", "not_applicable", "blocked"})
VALID_REVIEW_STATUSES = frozenset({"passed", "changes_requested", "failed", "not_run", "not_applicable", "unavailable"})
VALID_REVIEWER_TYPES = frozenset({"independent", "self"})
VALID_SEVERITIES = frozenset({"critical", "major", "minor", "info"})
BLOCKING_SEVERITIES = frozenset({"critical", "major"})
VALID_FINDING_STATUSES = frozenset({"open", "resolved", "fixed"})
RESOLVED_FINDING_STATUSES = frozenset({"resolved", "fixed"})


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _fail(code: str, message: str, exit_code: int = 2) -> int:
    payload = {"ok": False, "schema_version": SCHEMA_VERSION, "error_code": code, "error": message}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    sys.stderr.write(f"verify_completion error [{code}]: {message}\n")
    return exit_code


def _read_json_stdin() -> tuple[dict[str, Any] | None, str | None, str | None]:
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES: return None, "input_too_large", f"Input exceeds {MAX_INPUT_BYTES} bytes."
    if not raw.strip(): return None, "empty_input", "Expected JSON object on stdin."
    try: data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc: return None, "invalid_json", f"Malformed JSON: {exc}"
    return (data, None, None) if isinstance(data, dict) else (None, "invalid_schema", "Top-level JSON must be object.")


def _norm_approach(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def evaluate_retry(data: dict[str, Any]) -> dict[str, Any]:
    task = data.get("task")
    if not isinstance(task, dict):
        return {"ok": False, "schema_version": SCHEMA_VERSION, "error_code": "missing_task", "error": "Field 'task' object is required."}
    tid = task.get("task_id")
    if not isinstance(tid, str) or not tid.strip():
        return {"ok": False, "schema_version": SCHEMA_VERSION, "error_code": "missing_task_id", "error": "task.task_id (non-empty string) is required."}
    tid = tid.strip()

    raw_retries = task.get("retries", task.get("retry_count", 0))
    if not _is_int(raw_retries) or raw_retries < 0:
        return {"ok": False, "schema_version": SCHEMA_VERSION, "error_code": "invalid_retries", "error": "task.retries must be a non-negative integer."}
    raw_max = task.get("max_retries", DEFAULT_MAX_RETRIES)
    if not _is_int(raw_max) or raw_max < 0:
        return {"ok": False, "schema_version": SCHEMA_VERSION, "error_code": "invalid_max_retries", "error": "task.max_retries must be a non-negative integer."}

    override_ok = data.get("user_approved_retry_override", False) is True
    effective_max = min(raw_max, MAX_OVERRIDE_RETRIES) if override_ok else min(raw_max, DEFAULT_MAX_RETRIES)

    raw_failed = task.get("failed_approaches", [])
    if not isinstance(raw_failed, list) or not all(isinstance(x, str) for x in raw_failed):
        return {"ok": False, "schema_version": SCHEMA_VERSION, "error_code": "invalid_failed_approaches", "error": "task.failed_approaches must be a list of strings."}
    failed_approaches = [x.strip() for x in raw_failed if x.strip()]
    failed_norm = {_norm_approach(x) for x in failed_approaches}

    raw_reason = data.get("failure_reason", "")
    if not isinstance(raw_reason, str):
        return {"ok": False, "schema_version": SCHEMA_VERSION, "error_code": "invalid_failure_reason", "error": "failure_reason must be a string."}
    failure_reason = raw_reason.strip()

    updated_task = dict(task)
    updated_task["retries"] = raw_retries
    updated_task["max_retries"] = effective_max
    updated_task["failed_approaches"] = list(failed_approaches)
    if failure_reason and _norm_approach(failure_reason) not in failed_norm:
        updated_task["failed_approaches"].append(failure_reason)
        failed_norm.add(_norm_approach(failure_reason))

    if raw_retries >= effective_max:
        updated_task["status"] = "failed"
        return {"ok": False, "schema_version": SCHEMA_VERSION, "retry_allowed": False, "exhausted": True, "reason_code": "retry_limit_exhausted", "reason": f"Retry limit reached ({raw_retries}/{effective_max}) for {tid!r}.", "updated_task": updated_task}

    proposed = data.get("proposed_approach")
    if not isinstance(proposed, str) or not proposed.strip():
        return {"ok": False, "schema_version": SCHEMA_VERSION, "retry_allowed": False, "exhausted": False, "reason_code": "missing_proposed_approach", "reason": "Distinct non-empty proposed_approach required.", "updated_task": updated_task}
    if _norm_approach(proposed) in failed_norm:
        return {"ok": False, "schema_version": SCHEMA_VERSION, "retry_allowed": False, "exhausted": False, "reason_code": "duplicate_failed_approach", "reason": f"Refusing duplicate failed approach: {proposed.strip()!r}", "updated_task": updated_task}

    updated_task["retries"] = raw_retries + 1
    updated_task["status"] = "ready"
    return {"ok": True, "schema_version": SCHEMA_VERSION, "retry_allowed": True, "exhausted": False, "reason_code": "retry_approved", "reason": f"Retry {updated_task['retries']}/{effective_max} approved.", "updated_task": updated_task}


def _check_binding(ev: dict[str, Any], label: str, tid: str, cur_rev: str, cur_fp: str, errors: list[str], *, require_ctx: bool) -> bool:
    ok = True
    ev_tid = ev.get("task_id")
    if not isinstance(ev_tid, str) or not ev_tid.strip(): errors.append(f"{label} missing task_id."); ok = False
    elif tid and ev_tid.strip() != tid: errors.append(f"{label} task_id mismatch ({ev_tid.strip()!r} != {tid!r})."); ok = False
    if require_ctx or cur_rev:
        ev_rev = ev.get("revision")
        if not cur_rev: errors.append(f"{label}: current_revision missing."); ok = False
        elif not isinstance(ev_rev, str) or not ev_rev.strip(): errors.append(f"{label} missing revision."); ok = False
        elif ev_rev.strip() != cur_rev: errors.append(f"Stale {label}: revision {ev_rev.strip()!r} != {cur_rev!r}."); ok = False
    if require_ctx or cur_fp:
        ev_fp = ev.get("workspace_fingerprint")
        if not cur_fp: errors.append(f"{label}: workspace_fingerprint missing."); ok = False
        elif not isinstance(ev_fp, str) or not ev_fp.strip(): errors.append(f"{label} missing workspace_fingerprint."); ok = False
        elif ev_fp.strip() != cur_fp: errors.append(f"Stale {label}: workspace_fingerprint mismatch."); ok = False
    return ok


def _check_opt_list(obj: dict[str, Any], key: str, label: str, errors: list[str]) -> list[Any] | None:
    if key not in obj:
        return []
    val = obj[key]
    if not isinstance(val, list):
        errors.append(f"{label}.{key} must be a list, got {type(val).__name__}.")
        return None
    return val


def evaluate_completion(data: dict[str, Any]) -> dict[str, Any]:
    task = data.get("task")
    if not isinstance(task, dict):
        return {"ok": False, "schema_version": SCHEMA_VERSION, "verified_completion": False, "errors": ["Field 'task' object is required."]}

    errors: list[str] = []
    warnings: list[str] = []
    gate_results: dict[str, str] = {}

    raw_tid = task.get("task_id")
    tid = raw_tid.strip() if isinstance(raw_tid, str) else ""
    if not tid:
        errors.append("task.task_id (non-empty string) is required.")

    role = task.get("role", "backend-developer")
    if not isinstance(role, str) or role not in VALID_ROLES:
        errors.append(f"Invalid task.role: {role!r}.")
        role = "backend-developer"

    complexity = task.get("complexity", "medium")
    if not isinstance(complexity, str) or complexity not in VALID_COMPLEXITIES:
        errors.append(f"Invalid task.complexity: {complexity!r}.")
        complexity = "medium"

    task_type = task.get("task_type", "feature_implementation")
    if not isinstance(task_type, str) or not task_type.strip():
        errors.append("task.task_type must be a non-empty string.")
        task_type = "feature_implementation"

    raw_rev = data.get("current_revision", task.get("current_revision", ""))
    cur_rev = raw_rev.strip() if isinstance(raw_rev, str) else ""
    raw_fp = data.get("workspace_fingerprint", task.get("workspace_fingerprint", ""))
    cur_fp = raw_fp.strip() if isinstance(raw_fp, str) else ""

    raw_req_gates = data.get("requested_gates", [])
    if not isinstance(raw_req_gates, list) or not all(isinstance(g, str) for g in raw_req_gates):
        errors.append("requested_gates must be a list of strings.")
        requested_gates: set[str] = set()
    else:
        requested_gates = set(raw_req_gates)

    # 1. Worker report (untrusted)
    worker_report = data.get("worker_report")
    if worker_report is not None:
        if not isinstance(worker_report, dict):
            errors.append("worker_report must be an object.")
        else:
            wr_tid = worker_report.get("task_id")
            if not isinstance(wr_tid, str) or (tid and wr_tid.strip() != tid):
                errors.append(f"worker_report task_id mismatch or missing ({wr_tid!r} != {tid!r}).")
            if worker_report.get("status") not in ("done", "completed"):
                errors.append(f"worker_report reported non-passing status: {worker_report.get('status')!r}.")

    # Determine whether code/workspace verification context is mandatory
    scope_ev = data.get("scope_evidence")
    actual_changes_present = False
    if isinstance(scope_ev, dict) and isinstance(scope_ev.get("attributed_changes"), list) and len(scope_ev["attributed_changes"]) > 0:
        actual_changes_present = True
    raw_has_code = data.get("has_code_changes")
    if raw_has_code is not None and not isinstance(raw_has_code, bool):
        errors.append("has_code_changes must be a boolean if provided.")
        raw_has_code = None
    is_code_task = actual_changes_present or (task_type not in NON_CODE_TASK_TYPES) or (raw_has_code is True)

    # 2. Scope gate (FAIL-CLOSED + bound to task_id/revision/workspace_fingerprint for code tasks)
    if not isinstance(scope_ev, dict):
        errors.append("Missing required scope_evidence object."); gate_results["scope"] = "missing"
    else:
        pv = _check_opt_list(scope_ev, "policy_violations", "scope_evidence", errors)
        oos = _check_opt_list(scope_ev, "out_of_scope_files", "scope_evidence", errors)
        mp = _check_opt_list(scope_ev, "modified_pre_existing_files", "scope_evidence", errors)
        up = _check_opt_list(scope_ev, "unverified_pre_existing_files", "scope_evidence", errors)
        att = _check_opt_list(scope_ev, "attributed_changes", "scope_evidence", errors)
        if any(x is None for x in (pv, oos, mp, up, att)): gate_results["scope"] = "malformed"
        elif role in READ_ONLY_ROLES and att: errors.append(f"Read-only role '{role}' modified: {att}"); gate_results["scope"] = "failed"
        elif pv: errors.append(f"Scope policy violations: {pv}"); gate_results["scope"] = "failed"
        elif oos: errors.append(f"Out-of-scope edits: {oos}"); gate_results["scope"] = "failed"
        elif mp: errors.append(f"Baseline files modified/deleted: {mp}"); gate_results["scope"] = "failed"
        elif up: errors.append(f"Baseline files unverified: {up}"); gate_results["scope"] = "unverified"
        elif scope_ev.get("scope_ok") is not True: errors.append("scope_evidence.scope_ok must be true."); gate_results["scope"] = "failed"
        elif is_code_task or any(k in scope_ev for k in ("task_id", "revision", "workspace_fingerprint")):
            gate_results["scope"] = "passed" if _check_binding(scope_ev, "scope_evidence", tid, cur_rev, cur_fp, errors, require_ctx=is_code_task) else "stale_or_unbound"
        else: gate_results["scope"] = "passed"

    # 3. Critical confirmation invariant
    requires_conf = (complexity == "critical") or (task.get("requires_confirmation") is True)
    user_confirmed = (data.get("user_confirmed") is True) or (task.get("user_confirmed") is True)
    if requires_conf and not user_confirmed:
        gate_results["confirmation"] = "failed"
        errors.append("Critical/high-risk task requires explicit user_confirmed=true before completion.")
    else:
        gate_results["confirmation"] = "passed" if requires_conf else "not_required"

    # 4. Test evidence gate (strict exit_code == 0 for passed)
    tests_required = is_code_task or ("tests" in requested_gates)
    test_ev = data.get("test_evidence")
    if not isinstance(test_ev, dict):
        if tests_required: errors.append("Missing required test_evidence object."); gate_results["tests"] = "missing"
        else: gate_results["tests"] = "not_required"
    else:
        t_status, t_rationale, t_cmd, t_out, t_exit = test_ev.get("status"), test_ev.get("rationale", ""), test_ev.get("command", ""), test_ev.get("output_summary", ""), test_ev.get("exit_code")
        t_exception = test_ev.get("user_approved_exception") is True
        if not isinstance(t_status, str) or t_status not in VALID_TEST_STATUSES:
            errors.append(f"Invalid test_evidence.status: {t_status!r}"); gate_results["tests"] = "failed"
        elif t_status == "passed":
            bound_ok = _check_binding(test_ev, "test_evidence", tid, cur_rev, cur_fp, errors, require_ctx=tests_required)
            valid_out = isinstance(t_cmd, str) and bool(t_cmd.strip()) and isinstance(t_out, str) and bool(t_out.strip()) and _is_int(t_exit) and t_exit == 0
            if not bound_ok: gate_results["tests"] = "stale_or_unbound"
            elif not valid_out: errors.append("test_evidence 'passed' requires command, output_summary, and integer exit_code == 0."); gate_results["tests"] = "unverified"
            else: gate_results["tests"] = "passed"
        elif t_status == "not_applicable":
            if is_code_task and not t_exception: errors.append("Test 'not_applicable' disallowed for code without user_approved_exception=true."); gate_results["tests"] = "failed"
            elif not isinstance(t_rationale, str) or not t_rationale.strip(): errors.append("Test 'not_applicable' requires rationale."); gate_results["tests"] = "failed"
            else: gate_results["tests"] = "not_applicable"
        elif tests_required: errors.append(f"Test gate not satisfied (status={t_status!r})."); gate_results["tests"] = "failed"
        else: gate_results["tests"] = "not_required"

    # 5. Review evidence gate
    needs_indep = (complexity in ("complex", "critical") and is_code_task)
    needs_any_review = (complexity in ("medium", "complex", "critical") and is_code_task) or ("review" in requested_gates)
    rev_ev = data.get("review_evidence")
    if not isinstance(rev_ev, dict):
        if needs_any_review:
            errors.append("Missing required review_evidence object.")
            gate_results["review"] = "missing"
        else:
            gate_results["review"] = "not_required"
    else:
        r_status = rev_ev.get("status")
        r_type = rev_ev.get("reviewer_type")
        waived_indep = rev_ev.get("user_waived_independent_review") is True
        findings = _check_opt_list(rev_ev, "findings", "review_evidence", errors)
        scope_viol = _check_opt_list(rev_ev, "scope_violations", "review_evidence", errors)

        unresolved_blocking = (findings is None) or (scope_viol is None)
        if findings is not None:
            for f in findings:
                if not isinstance(f, dict): errors.append("Each finding must be an object."); unresolved_blocking = True; continue
                sev, fst = f.get("severity"), f.get("status", "open")
                if not isinstance(sev, str) or sev.lower() not in VALID_SEVERITIES: errors.append(f"Invalid finding severity: {sev!r}."); unresolved_blocking = True; continue
                if not isinstance(fst, str) or fst.lower() not in VALID_FINDING_STATUSES: errors.append(f"Invalid finding status: {fst!r}."); unresolved_blocking = True; continue
                if sev.lower() in BLOCKING_SEVERITIES and fst.lower() not in RESOLVED_FINDING_STATUSES: errors.append(f"Unresolved {sev.lower()} finding: {f.get('issue')!r}"); unresolved_blocking = True
        if scope_viol: errors.append(f"Review scope violations: {scope_viol}"); unresolved_blocking = True

        if not isinstance(r_status, str) or r_status not in VALID_REVIEW_STATUSES:
            errors.append(f"Invalid review_evidence.status: {r_status!r}")
            gate_results["review"] = "failed"
        elif unresolved_blocking:
            gate_results["review"] = "failed"
        elif r_status in ("failed", "changes_requested"):
            errors.append(f"Review gate failed with status {r_status!r}.")
            gate_results["review"] = "failed"
        elif needs_indep or needs_any_review:
            if r_status != "passed":
                errors.append(f"Required review gate not satisfied (status={r_status!r}).")
                gate_results["review"] = "failed"
            elif not isinstance(r_type, str) or r_type not in VALID_REVIEWER_TYPES:
                errors.append(f"Passed review requires valid reviewer_type ('independent' or 'self'), got {r_type!r}.")
                gate_results["review"] = "unverified"
            elif not _check_binding(rev_ev, "review_evidence", tid, cur_rev, cur_fp, errors, require_ctx=is_code_task):
                gate_results["review"] = "stale_or_unbound"
            elif needs_indep and r_type != "independent":
                if r_type == "self" and waived_indep:
                    gate_results["review"] = "passed_self_with_waiver"
                    warnings.append("Independent review waived by user; completed with self-review only.")
                else:
                    errors.append(f"Mandatory independent review not satisfied for {complexity} task (reviewer_type={r_type!r}).")
                    gate_results["review"] = "independent_review_required"
            else:
                gate_results["review"] = f"passed_{r_type}"
        else:
            gate_results["review"] = "not_required"

    verified = len(errors) == 0
    return {
        "ok": verified, "schema_version": SCHEMA_VERSION, "task_id": tid,
        "verified_completion": verified, "recommended_status": "completed" if verified else "blocked",
        "gate_results": gate_results, "errors": errors, "warnings": warnings,
    }


def main() -> int:
    data, err_code, err_msg = _read_json_stdin()
    if err_code is not None or data is None:
        return _fail(err_code or "invalid_input", err_msg or "Invalid input.")
    action = data.get("action", "verify_completion")
    if not isinstance(action, str):
        return _fail("invalid_action", "Field 'action' must be a string.")
    action = action.strip().lower()
    if action == "evaluate_retry":
        result = evaluate_retry(data)
    elif action == "verify_completion":
        result = evaluate_completion(data)
    else:
        return _fail("unknown_action", f"Unknown action {action!r}.")
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
