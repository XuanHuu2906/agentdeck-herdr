# AgentDeck — Coding Orchestrator (Agensi Free) v0.1.3 Release Notes

**Release Date:** 2026-12-29  
**Package:** `agentdeck-orchestrator-free-v0.1.3.zip`  
**SHA-256:** `ce307d8c196a63b2a6f0be994b0dd7456b8920b6ca8340c916db15831645768e`  
**Size:** `44,007` bytes (18 text files, `SKILL.md` at archive root, all 5 scripts < 20,000 bytes)  
**License:** Apache-2.0  

## Overview

Version `0.1.3` is the initial submission-ready release of **AgentDeck — Coding Orchestrator (Free)** for Agensi, packaged as a self-contained, host-neutral coding orchestration skill with zero external runtime dependencies and full preservation of the existing AgentDeck Herdr desktop, CLI, and MCP components.

## Highlights

- **Standalone Portable Core:** Ships `SKILL.md`, 5 Python 3.10+ standard-library helper scripts (`classify_task.py`, `validate_task_graph.py`, `check_file_scope.py`, `inspect_project.py`, `verify_completion.py`), 5 progressive-load reference documents, 4 structured workflow templates, and full Apache-2.0 legal notices (`LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`).
- **Fail-Closed Completion and Retry Gates:** Binds `scope_evidence`, `test_evidence` (requiring strict integer `exit_code == 0`, command, and output summary), and `review_evidence` to `task_id`, `current_revision`, and `workspace_fingerprint`. Enforces mandatory confirmation on critical tasks, blocks unresolved critical/major review findings, and rejects repeated failed retry approaches.
- **Hardened Git Baseline and File-Scope Protection:** Uses NUL-separated, non-mutating Git commands with `core.fsmonitor=false`, `core.hooksPath=/dev/null`, `--no-renames`, and `--full-name` index inspection. Tracks both Git index OIDs and worktree hashes, preserves pre-existing dirty/staged/untracked files (including Unicode filenames and approved subdirectories), rejects out-of-scope lexical symlinks and sensitive-target aliases, and fails closed on truncated baselines or missing live repository roots.
- **Strict DAG and Policy Budget Enforcement:** Validates current and projected transition states across `running`, `reviewing`, and `testing` tasks, enforces explicit write scopes in both `native-delegation` and `sequential` modes, and blocks silent edits in `review-only` and `delegate-first` modes when native delegation is unavailable.

## Verification Summary

- **Automated Local Suites:** `92/92 PASS` (22 Free QA scenarios, 24 independent audit hardening regressions across three audit passes, and 46 existing AgentDeck regression tests).
- **Extracted ZIP Verification:** Deterministic build verified twice with identical SHA-256; all five scripts confirmed below 20,000 bytes and runnable from isolated temporary directories without sibling imports.
- **Live Native Host Validation:** Verified on Codex CLI (`0.180.0`, both `--subagents` and `--no-subagents` modes) and Antigravity native subagents in isolated test repositories. Agensi MCP live delivery, Claude Code, and Cursor remain `NOT_TESTED` until platform preview/submission.
