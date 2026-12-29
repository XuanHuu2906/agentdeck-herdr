# Review Report (Read-Only)

```json
{
  "task_id": "{{task_id}}",
  "reviewer_type": "independent | self",
  "status": "passed | changes_requested | failed | unavailable",
  "revision": "{{git_head_or_revision}}",
  "workspace_fingerprint": "{{workspace_fingerprint}}",
  "files_reviewed": [],
  "findings": [
    {
      "severity": "critical | major | minor",
      "status": "open | resolved",
      "file": "",
      "issue": "",
      "recommendation": ""
    }
  ],
  "scope_violations": [],
  "summary": ""
}
```

## Reviewer Rules
- Inspect only the relevant diff and directly referenced files.
- Do not modify any repository file.
- Unresolved `critical` or `major` findings block completion even if `status` is set to `passed`.
