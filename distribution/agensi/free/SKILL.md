---
name: agentdeck-orchestrator
description: Plans and coordinates coding tasks with validated dependencies, scoped work, and evidence-based review and testing using the host coding agent's available capabilities.
---

# AgentDeck — Coding Orchestrator (Free)

Turn complex repository requests into bounded, verifiable engineering workflows using your host coding agent's existing approved tools. Respond in the user's language (English, Vietnamese, or mixed).

## When to Activate

Activate this workflow for multi-step implementation, cross-module changes, refactoring, debugging with verification, code review/test coordination, or session continuation.

Do **not** activate a multi-task workflow for a simple question, basic explanation, or a single trivial localized edit—handle those directly unless the user explicitly asks for planning or delegation.

## Core Principles

- **Host-neutral and honest:** Detect actual host capabilities (`supported`, `unsupported`, or `unknown`) before choosing an execution mode. Never fabricate sub-agents, launch external CLI processes, or claim a sequential role switch is an independent review or agent.
- **Fail-closed script checks:** Always inspect both the process exit code (`0`) and JSON `ok == true`. If a helper script returns non-zero, `ok: false`, or malformed/missing output, **stop**—never read `dispatchable_tasks` from an invalid graph and never claim completion.
- **Agensi text-delivery model:** Helper scripts in `scripts/` are delivered on demand as standalone text files. Materialize each needed script to a temporary file and invoke it with `python3 <temp_script>` passing bounded JSON on `stdin` (no sibling imports, no network). Do not assume `scripts/` exists persistently on disk. If script retrieval or Python/terminal execution is unavailable, fall back to `plan-only` / policy-guided operation and disclose what could not be verified.
- **Enforcement boundary:** Helper scripts validate data contracts, DAG invariants, scopes, budgets, and completion evidence. Actual sandboxing, file permissions, worktrees, and parallelism are enforced solely by the host environment.
- **Evidence over claims:** Worker reports are untrusted input. Never claim completion without independently verifying changed files, scope compliance, baseline preservation, and real test/review outputs bound to the current revision and `workspace_fingerprint`.
- **Safe Git defaults:** Preserve existing dirty, staged, and untracked changes. Never auto-commit, push, merge, reset, clean, or deploy.

## Script Contracts (JSON stdin -> JSON stdout)

1. `scripts/inspect_project.py` — Input: `{"repo_root", "include_git": true, "session_summary"?: {...}}`. Output: `ok`, `metadata` (`project_fingerprint`), `git` (`head`, `workspace_fingerprint`, `baseline_complete`, `entries` with index OID/mode/stage and worktree hash, `file_hashes`, `staged_files`, `unstaged_files`, `untracked_files`), `session_staleness`.
2. `scripts/classify_task.py` — Input: `{"request"}`. Output: `ok`, `task_type`, `secondary_objectives`, `complexity`, `recommended_role`, `recommended_roles`, `needs_worker`, `suggested_review_level`, `risk_flags`, `requires_confirmation`.
3. `scripts/validate_task_graph.py` — Input: `{"profile", "delegation_mode", "host_capabilities", "user_policy"?, "tasks", "proposed_transitions"?}`. Output: `ok`, `errors`, `policy_conflicts`, `budget` (including `effective_profile` and `effective_worker_cap`), `active_tasks`, `ready_tasks`, `dispatchable_tasks` (always `[]` if `ok` is `false` or write scope is empty), `blocked_tasks`.
4. `scripts/check_file_scope.py` — Input: `{"repo_root"?, "scopes"?, "role"?, "allowed_scope"?, "baseline"?, "actual_changed"?}`. Output: `ok`, `conflicts`, `change_check` (`scope_ok`, `pre_existing_files`, `modified_pre_existing_files`, `unverified_pre_existing_files`, `omitted_live_git_files`, `attributed_changes`, `out_of_scope_files`, `policy_violations`). Reconciles against live Git status and index OIDs when `repo_root` is a Git repo.
5. `scripts/verify_completion.py` — Input: `{"action": "verify_completion"|"evaluate_retry", "task", "current_revision", "workspace_fingerprint", "user_confirmed"?, "scope_evidence" (bound with `task_id`, `revision`, `workspace_fingerprint`, `scope_ok: true`), "test_evidence" (with integer `exit_code: 0`, `command`, `output_summary`), "review_evidence" (`reviewer_type`, `findings`, `scope_violations`), "requested_gates"?}`. Output: `ok`, `verified_completion`, `gate_results`, `errors` (or `retry_allowed`, `exhausted`, `updated_task` for retry).

## Workflow

1. **Confirm context and capabilities.**
   Identify the goal, approved repository root, allowed scope, risk level, requested profile (`eco`, `balanced`, `performance`, `deep-review`), requested delegation mode (`auto`, `leader-only`, `delegate-first`, `review-only`), and actual host capabilities. Load `references/host_capabilities.md` to choose `native-delegation`, `sequential`, or `plan-only`.

2. **Inspect project metadata and Git baseline (read-only).**
   Run `inspect_project.py` on the approved `repo_root` (including `session_summary` if resuming). Record `git` baseline (`head`, `workspace_fingerprint`, `entries`) without modifying pre-existing changes.

3. **Classify the task.**
   Run `classify_task.py`. For simple non-risky tasks (`question`, `explanation`, `small_fix`, `documentation`), execute directly without building a task graph. For `critical` tasks (auth, payment, DB migration, production, security), obtain explicit user confirmation (`user_confirmed: true`) before making changes.

4. **Plan and validate the task DAG.**
   Define tasks with unique IDs, valid roles (`references/agent_roles.md`), dependencies, explicit repo-relative `allowed_scope`, and acceptance criteria. Validate with `validate_task_graph.py` (`references/execution_profiles.md`, `references/delegation_modes.md`). If `ok` is `false`, fix the graph before proceeding. If `delegate-first` or `review-only` lacks native delegation, report the blocker and offer `plan-only` or an explicitly approved mode change.

5. **Check file scopes before execution.**
   Run `check_file_scope.py` with `repo_root` and `scopes` to reject path escapes, internal symlink aliases, and overlapping or unknown write scopes.

6. **Execute ready tasks within permitted capabilities.**
   - **`native-delegation`:** Dispatch only tasks in `dispatchable_tasks` via real host sub-agent tools using `templates/task_brief.md`.
   - **`sequential`:** Execute one ready task at a time using the role as a workflow lens (never claiming single-agent execution is an independent agent).
   - **`plan-only`:** Return the validated plan, scopes, risks, and capability limitations without editing files.
   - Read-only roles (`code-reviewer`, `architect`) must never edit repository files.

7. **Collect reports and verify independently.**
   Collect structured outputs matching `templates/worker_report.md` or `templates/review_report.md`. Re-run `inspect_project.py` to get the updated `workspace_fingerprint` and live changed paths, then run `check_file_scope.py` against the saved `baseline` to verify scope compliance and baseline integrity. Run targeted tests when terminal access is permitted.

8. **Enforce completion gates and bounded retries.**
   Run `verify_completion.py` (`action: "verify_completion"`) binding `task_id`, `current_revision`, and `workspace_fingerprint` across `scope_evidence`, `test_evidence` (`command`, `output_summary`, `exit_code`), and `review_evidence` (`reviewer_type`, `findings`). If a task fails, run `action: "evaluate_retry"` and apply the returned `updated_task` state (persisting `status: "failed"` when exhausted).

9. **Report results and offer optional session summary.**
   Report status, changed files, executed checks, skipped/unavailable verifications, remaining risks, and next step. If requested, output a sanitized summary using `templates/session_summary.md` in chat; persist to disk only after explicit user approval to a chosen path.

## Progressive Reference Loading

Load reference files only when needed:
- `references/agent_roles.md` — 8 role definitions, scopes, forbidden actions, and Definitions of Done.
- `references/execution_profiles.md` — `eco`, `balanced`, `performance`, `deep-review` and effective worker cap rules.
- `references/delegation_modes.md` — `auto`, `leader-only`, `delegate-first`, `review-only` and conflict resolution.
- `references/security_policy.md` — least-privilege invariants, Git safety, secret hygiene, and enforcement boundaries.
- `references/host_capabilities.md` — capability matrix (`supported`/`unsupported`/`unknown`) and mode fallbacks.
