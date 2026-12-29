# Task Brief

- **Task ID:** `{{task_id}}`
- **Title:** {{title}}
- **Assigned Role:** `{{role}}` ({{read_only_label}})
- **Complexity:** `{{complexity}}`
- **Dependencies:** {{dependencies}}
- **Repository Root:** `{{repo_root}}` (approved workspace only)
- **Allowed Scope:**
  {{allowed_scope_bullets}}

## Objective
{{objective}}

## Acceptance Criteria
{{acceptance_criteria_bullets}}

## Constraints
- Work strictly inside the approved repository root and listed `allowed_scope`.
- Do not read or expose secret files (`.env*`, private keys, credential stores).
- Do not spawn sub-agents or launch external agent processes.
- Do not run `git commit`, `git push`, `git merge`, `git rebase`, `git reset --hard`, or `git clean -fd`.
- If this role is read-only (`code-reviewer` or `architect`), do not modify any repository files.
- Return a structured Worker Report or Review Report with verifiable evidence (commands, outputs, changed paths).
