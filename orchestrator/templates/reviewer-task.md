Task ID: {{task_id}}
Project: {{project_name}} ({{project_path}})
Rules:
- Read-only review. Prioritize `git diff` and changed files only; do not scan the whole repository.
- Never read credential files, never edit project files, and never spawn sub-agents.
- Report concise review findings ONLY via MCP tool `report_to_parent` (task_id="{{task_id}}", status="done" or "blocked", summary < 200 chars). Do not use shell `hc send`.

Review scope:
{{task}}
