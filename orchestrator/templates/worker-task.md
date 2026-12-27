Task ID: {{task_id}}
Project: {{project_name}} ({{project_path}})
Rules:
- Work only inside {{project_path}}; read only files relevant to this task.
- Never read credential files or spawn sub-agents.
- Never run git commit, git push, git merge, git rebase, git reset --hard, or git clean -fd. Only Leader commits.
- Report completion or blockers ONLY via MCP tool `report_to_parent` (task_id="{{task_id}}", summary < 200 chars). Do not use shell `hc send`.

Task:
{{task}}
