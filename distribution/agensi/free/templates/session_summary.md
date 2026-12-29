# Session Summary (Sanitized — User-Owned)

> Default delivery: output in chat. Persist to a file only after explicit user approval and to a user-chosen path. Never store secrets, tokens, or credentials.

```json
{
  "schema_version": "1.1",
  "project_name": "{{project_name}}",
  "project_fingerprint": "{{project_fingerprint}}",
  "recorded_branch": "{{branch}}",
  "recorded_head": "{{head}}",
  "recorded_workspace_fingerprint": "{{workspace_fingerprint}}",
  "recorded_dirty_files": [],
  "policy": {
    "profile": "{{profile}}",
    "delegation_mode": "{{delegation_mode}}",
    "execution_mode": "{{execution_mode}}"
  },
  "goal": "{{current_goal}}",
  "tasks": [],
  "evidence_pointers": [],
  "unresolved_blockers": [],
  "next_actions": []
}
```

## Continuation Revalidation
Before resuming from this summary:
1. Run `inspect_project.py` with `session_summary` populated from the fields above.
2. If `session_staleness.is_stale` is `true`, report the stale reasons (`project_fingerprint_changed`, `git_head_changed`, `git_branch_changed`, `workspace_fingerprint_changed`, or `working_tree_dirty_files_changed`) and revalidate file scopes before executing any pending task.
