# Host Capability Contract and Execution Modes

Determine capabilities from actual available host tools—not from a product name alone. Record each capability as `supported`, `unsupported`, or `unknown` with concrete evidence.

## Capability Checklist
1. **Read approved workspace** (`read_workspace`)
2. **Edit approved workspace** (`edit_workspace`)
3. **Execute terminal commands** (`terminal`) — required for running `scripts/*.py` and targeted tests
4. **Git inspection** (`git_inspection`) — read-only `git status` / `git diff` / `git rev-parse`
5. **Native delegation** (`native_delegation`) — real sub-agent spawn, result collection, and concurrency cap (`max_concurrent_workers`)
6. **Worktree or workspace isolation** (`worktree_isolation`, optional)
7. **User-approved output persistence** (`output_persistence`, optional)

## Execution Modes

| Execution Mode | Required Capabilities | Behavior |
|---|---|---|
| `native-delegation` | `edit_workspace: supported`, `native_delegation: supported`, `effective_worker_cap >= 1` | Schedule and collect real worker outputs within effective cap and non-overlapping write scopes. |
| `sequential` | `edit_workspace: supported`, compatible `delegation_mode` (`auto` or `leader-only`) | Single host agent executes one ready task at a time. Roles are workflow lenses, not independent agents. |
| `plan-only` | `edit_workspace != supported`, or Python/terminal/delegation constraints prevent authorized execution | Return validated task plan, scopes, dependencies, acceptance criteria, and explicit capability limitations. |

## Missing Python or Terminal Fallback
If the host lacks Python 3.10+ or terminal execution:
- Do not fabricate script outputs or claim automated test verification.
- Apply the workflow rules directly in `plan-only` or manually verified `sequential` mode (if edits are permitted), and explicitly state which checks could not be executed.
