# Agent Roles

AgentDeck includes 8 specialized roles managed by a central Role Registry (`agentdeck role list`):

| Role ID | Default Provider | Scope |
| :--- | :--- | :--- |
| `leader` | `antigravity` | Analyzes requests, plans tasks, delegates, verifies diffs/tests, updates memory |
| `architect` | `codex` | System design, API contracts, architecture trade-offs |
| `backend-developer` | `codex` | Server APIs, business logic, database access |
| `frontend-developer` | `antigravity` | UI components, state, styling |
| `ml-engineer` | `codex` | Data pipelines, evaluation, training scripts |
| `code-reviewer` | `codex` | Read-only Git diff review; forbidden from editing files |
| `tester` | `antigravity` | Targeted unit/integration tests and verification |
| `devops-engineer` | `antigravity` | Docker, local dev setup, CI/CD configs (no production deploy) |

Only the active role's prompt is loaded into a Worker's context. Override any role per project with `agentdeck role set-provider <role> <provider> --project <name>`.
