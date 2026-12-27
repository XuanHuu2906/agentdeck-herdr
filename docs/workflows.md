# Multi-Agent Workflows

## Execution Profiles

- **Eco:** Leader-only; never spawns Workers.
- **Balanced (default):** Leader handles simple tasks directly and spawns at most 1 Worker for medium/complex tasks.
- **Performance:** Up to 2 independent Workers in parallel (guarded by file-overlap detection).
- **Deep Review:** Up to 4 Agents total (including Leader) when explicitly requested.

## Task Lifecycle & Self-Correction

1. Submit via **New Task** or `agentdeck task create --dispatch`.
2. AgentDeck captures a pre-task Git baseline (`HEAD`, staged, unstaged, untracked).
3. Leader analyzes, optionally spawns a scoped Worker, receives the MCP report, checks `git diff` and test results, retries up to `max_retry_rounds = 2` (never repeating a failed approach), optionally performs a safe local commit if enabled, updates Project Memory, and releases the Worker (`agentdeck worker release <addr> --accepted`).
