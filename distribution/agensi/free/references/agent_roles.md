# Agent Role Registry (8 Roles)

Provider and model selection are controlled by the host coding agent and user, never hardcoded by this skill.

| Role ID | Read-Only | Primary Purpose | Default Allowed Scope |
|---|---|---|---|
| `leader` | No | Orchestrates workflow, validates DAG/scopes, verifies evidence, synthesizes final report | Approved repository root |
| `architect` | Yes | Designs system boundaries, API contracts, data models, and migration plans | Read-only codebase inspection and design specs |
| `backend-developer` | No | Implements backend services, APIs, business logic, and data access | Explicitly assigned backend files |
| `frontend-developer` | No | Implements UI components, client state, styling, and API integration | Explicitly assigned frontend files |
| `ml-engineer` | No | Works on ML training/evaluation scripts, feature pipelines, and inference code | Explicitly assigned ML files (no large datasets/checkpoints in context) |
| `code-reviewer` | Yes | Inspects diffs for correctness, regressions, edge cases, and acceptance criteria | Read-only Git diff and directly referenced files |
| `tester` | No | Writes and runs targeted, non-destructive tests and reports empirical evidence | Explicitly assigned test files |
| `devops-engineer` | No | Diagnoses and updates local Docker, Compose, build, and CI configs | Explicitly assigned infrastructure/config files |

## Common Forbidden Actions (All Worker Roles)
- Never edit files outside `allowed_scope` or outside the approved repository root.
- Never read or expose secrets (`.env*`, private keys, credential stores).
- Never spawn sub-agents or launch external agent CLIs.
- Never run `git commit`, `git push`, `git merge`, `git rebase`, `git reset --hard`, or `git clean -fd`.
- Read-only roles (`architect`, `code-reviewer`) must never modify any file.

## Definition of Done
- **Implementation roles (`backend-developer`, `frontend-developer`, `ml-engineer`, `devops-engineer`):** Acceptance criteria met within scope; targeted build/test/config checks run with real output; structured worker report returned.
- **`tester`:** Targeted safe tests executed with empirical pass/fail counts; no failing tests deleted or silently skipped; structured worker report returned.
- **`code-reviewer`:** Relevant diff reviewed; zero files modified; severity-classified findings (or clean pass) returned in a review report.
- **`architect`:** Concrete minimal-risk design, file plan, risks, and acceptance criteria documented; zero unrelated edits.
- **`leader`:** All applicable scope, review, test, and confirmation gates independently verified; honest disclosure of any skipped or unavailable checks.
