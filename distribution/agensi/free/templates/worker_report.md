# Worker Report (Untrusted Until Independently Verified)

```json
{
  "task_id": "{{task_id}}",
  "role": "{{role}}",
  "status": "done | blocked | failed",
  "revision": "{{git_head_or_revision}}",
  "workspace_fingerprint": "{{workspace_fingerprint}}",
  "files_changed": [],
  "commands_run": [],
  "test_evidence": {
    "task_id": "{{task_id}}",
    "status": "passed | failed | not_run | not_applicable | blocked",
    "revision": "{{git_head_or_revision}}",
    "workspace_fingerprint": "{{workspace_fingerprint}}",
    "command": "",
    "exit_code": 0,
    "output_summary": "",
    "rationale": ""
  },
  "blockers": [],
  "failed_approach": "",
  "unverified_areas": [],
  "summary": ""
}
```

## Leader Verification Checklist
- Confirm `task_id`, `revision`, and `workspace_fingerprint` match the live workspace.
- Independently run `inspect_project.py` and `check_file_scope.py` against the saved `baseline`; never trust self-reported file lists.
- Verify targeted test output directly before passing `test_evidence` to `verify_completion.py`.
