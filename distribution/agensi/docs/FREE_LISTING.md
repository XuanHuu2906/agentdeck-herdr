# AgentDeck — Coding Orchestrator

**Skill Name:** `agentdeck-orchestrator`  
**Category:** Agents & Orchestration  
**Version:** `0.1.3`  
**Price:** Free  
**License:** Apache-2.0  

## Tagline

Turn complex repository tasks into scoped, dependency-validated, evidence-gated engineering workflows using your host coding agent's existing tools.

## Description

AgentDeck helps AI coding agents handle multi-step repository work with discipline instead of guesswork. When activated on a complex implementation, refactoring, debugging, or review request, it classifies the request, maps out a validated dependency graph, assigns clear engineering roles, checks file-scope boundaries against your Git baseline, and requires verifiable test and review evidence before claiming completion.

The skill operates completely standalone with five Python standard-library scripts and zero external services, network calls, or bundled dependencies. It adapts honestly to the host coding agent you already use: it dispatches real native subagents when the host supports and authorizes them, falls back cleanly to transparent sequential execution on single-agent hosts, and switches to plan-only mode when edits or delegation are restricted.

## Core Capabilities

- Classify English and Vietnamese coding requests deterministically, preserving combined objectives such as implementation paired with testing and flagging high-risk changes like authentication, payments, or database migrations for explicit confirmation.
- Validate task dependency graphs, projected state transitions, active worker caps, execution profiles (`eco`, `balanced`, `performance`, `deep-review`), and delegation modes (`auto`, `leader-only`, `delegate-first`, `review-only`) while blocking invalid graphs or unspecified write scopes from dispatch.
- Enforce repository-relative file-scope boundaries with POSIX case-sensitive authorization, canonical symlink alias conflict detection, hardened read-only Git inspection (with hooks and `fsmonitor` disabled), and full Git index plus worktree baseline preservation for pre-existing dirty, staged, or untracked files.
- Gate task completion on fresh, task-bound scope, test, and review evidence tied to the current Git revision and workspace fingerprint, requiring a zero test exit code, blocking unresolved critical or major review findings, and enforcing bounded non-repeating retries.
- Produce sanitized, user-owned session summaries in chat by default and detect stale context automatically if the repository branch, commit, or dirty working tree changes before resuming.

## Example Prompts

- *"Plan and implement the `/api/orders` backend endpoint and add unit tests, keeping backend and test changes scoped and verified before completing."*
- *"Review the current changes for correctness and regressions without modifying any files, and report severity-classified findings."*
- *"Run in `review-only` mode on this repository and plan the refactoring of `src/billing/` without making direct edits if native delegation is unavailable."*
- *"Continue from our last session summary after checking whether the repository revision or working tree has changed."*

## Permissions and Requirements

- **Workspace Read Access:** Required to inspect repository metadata and source files inside the user-approved project root.
- **Workspace Write Access (Execution Mode Only):** Required only when editing code; without write permission, the skill operates in `plan-only` mode.
- **Terminal Access and Python 3.10+ (Recommended):** Used to run the five standalone standard-library validation scripts and targeted project tests. No third-party packages or external installations are required.
- **Git (Optional, Read-Only):** Used strictly for read-only status, index, and revision inspection when permitted. The skill never performs automatic commits, pushes, merges, resets, or cleanups.
- **Network Access:** Not required. All helper scripts run locally with zero network imports or remote calls.

## Honest Limitations and Enforcement Boundary

- The bundled Python scripts validate planning data, dependency invariants, file scopes, baseline integrity, and completion evidence, but they do not provide OS-level sandboxing or filesystem isolation. Actual permissions, sandboxing, and worktree containment are enforced solely by your host coding agent.
- Native parallel delegation works only when the host coding agent provides and permits real subagent tools. On single-agent hosts, the skill runs in sequential or plan-only mode rather than simulating independent agents or independent reviews.
- This free skill includes no desktop interface, background daemon, telemetry, or external service integration.
