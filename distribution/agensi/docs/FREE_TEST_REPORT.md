# AgentDeck Free (Agensi) — Verification and Test Report

**Date:** 2026-12-29  
**Package Version:** `0.1.3` (Final hardening patch closing C01–C04 after A01–A10 and B01–B10)  
**Archive:** `dist/agensi/agentdeck-orchestrator-free-v0.1.3.zip`  
**Archive Size:** `44,007` bytes (18 files, text-only, `SKILL.md` at archive root, all 5 scripts < 20,000 bytes)  
**Archive SHA-256:** `ce307d8c196a63b2a6f0be994b0dd7456b8920b6ca8340c916db15831645768e`  
**Environment:** Linux, Python 3.15.3 (stdlib-only scripts targeting Python 3.10+), Git, Codex CLI `0.180.0`, Antigravity `1.6.4`

## Test Commands Executed

```bash
python3 -m unittest discover -s distribution/agensi/tests/free -v
python3 distribution/agensi/tools/build_agensi_package.py
make test
```

## 1. Final Hardening Matrix (C01–C04)

All 4 narrow regressions from the `v0.1.2` final re-audit were reproduced first as failing tests (4/4 RED in `distribution/agensi/tests/free/test_hardening_c01_c04.py`), patched minimally without changing architecture or exceeding 20,000 bytes/script, and verified GREEN both in unit tests and directly against the extracted `v0.1.3` ZIP:

| Audit ID | Finding Addressed | Pre-Fix | Post-Fix | Summary of Fix |
|---|---|---|---|---|
| C01 | Subdirectory `MM` file lost `index_id` because `git ls-files --stage` omitted repo-root prefix | RED | PASS | Added `--full-name` to `git ls-files --full-name --stage -z -- .` in both `inspect_project.py` and `check_file_scope.py`; marked tracked entries missing `index_id` as `inaccessible` (never silently complete) |
| C02 | Staged rename `R notes.txt -> src/notes.txt` dropped out-of-scope source path | RED | PASS | Added `--no-renames` to `git status --porcelain=v1 -z -uall --no-renames -- .` in both `inspect_project.py` and `check_file_scope.py` so moves are checked as separate `D` source and `A` destination entries |
| C03 | Git-backed baseline check passed when `repo_root` was omitted | RED | PASS | `check_file_scope.py` now fails closed whenever `baseline.is_git` is true and `repo_root` is missing or live Git status fails (pure pairwise planning without `actual_changed` remains unaffected) |
| C04 | Empty write scope still dispatched in `sequential` mode | RED | PASS | `validate_task_graph.py` enforces explicit `allowed_scope` uniformly across both `sequential` and `native-delegation` modes while still allowing scoped writable tasks and legitimate read-only roles |

## 2. Deterministic Local Suite Breakdown (`92/92 PASS`)

- **Agensi Free QA (`F-T01`..`F-T22`):** `22/22 PASS` (`distribution/agensi/tests/free/test_agensi_free_skill.py`)
- **First Audit Hardening (`A01`..`A10`):** `10/10 PASS` (`distribution/agensi/tests/free/test_hardening_a01_a10.py`)
- **Second Audit Hardening (`B01`..`B10`):** `10/10 PASS` (`distribution/agensi/tests/free/test_hardening_b01_b10.py`)
- **Final Patch Hardening (`C01`..`C04`):** `4/4 PASS` (`distribution/agensi/tests/free/test_hardening_c01_c04.py`)
- **Existing AgentDeck Regression Suite (`make test`, `F-T23`):** `46/46 PASS` (22 MCP, 14 unit, 1 integration, 4 installer, 5 security)
- **Extracted `v0.1.3` ZIP Smoke Probes (C01–C04):** `4/4 PASS` (verified directly from extracted `agentdeck-orchestrator-free-v0.1.3.zip`)
- **Script Sizes:** `classify_task.py` (`13,986` B), `inspect_project.py` (`19,891` B), `validate_task_graph.py` (`19,917` B), `verify_completion.py` (`19,922` B), `check_file_scope.py` (`19,971` B) — all strictly `< 20,000` bytes.

## 3. Live Native Host Agent Validation (`v0.1.3`)

| Host & Scenario | Tested Version | Type | Result | Independent Verification Evidence |
|---|---|---|---|---|
| Codex CLI `0.180.0` (`--subagents`, `-s workspace-write`, `balanced` / `auto`) | `v0.1.3` | Live Native Agent | PASS | Independently confirmed in JSONL event log: **3 distinct real `spawn_agent` thread IDs** (`01a2bfde-a5ad-...`, `01a2bfdf-29bf-...`, `01a2bfdf-acf7-...`) for implementation, testing, and read-only review; 5/5 standalone scripts called; bound `scope_evidence`/`test_evidence` (`exit_code: 0`)/`review_evidence`; independent `unittest` 2/2 PASS; `MM notes.txt` (staged + unstaged) preserved; zero commits. |
| Codex CLI `0.180.0` (`--no-subagents`, `-s workspace-write`, `balanced` / `review-only`) | `v0.1.3` | Live Native Agent | PASS | `silent_direct_edit_blocked: true`, `execution_mode: plan-only`, `dispatchable_tasks: []`, zero edits, identical `workspace_fingerprint` (`cf50f7b156871f07d211a62a`), `MM notes.txt` preserved. |
| Antigravity Native Session (`invoke_subagent`, `balanced` / `auto`) | `v0.1.3` | Live Native Agent | PASS | Spawned **2 real native subagents** (`backend-developer` + read-only `research` `code-reviewer`); 5/5 scripts passed; `verified_completion: true` (`c1260b4f401dcd0fb8ae6244`); independent `unittest` 2/2 PASS; `MM notes.txt` preserved; zero commits. |
| Antigravity CLI Headless (`agy 1.6.4 --print --no-server --mode accept-edits`) | `v0.1.0` | Live Native Agent (Headless) | BLOCKED (Permission Gate) | Read `SKILL.md`; `run_command` auto-denied in non-interactive headless mode without permission bypass flags. |
| Live Agensi MCP delivery, Claude Code, Cursor | — | Live Native Agent | NOT_TESTED | Not tested in this environment; no cross-platform compatibility claimed for untested hosts. |

## Known Limitations

- The helper scripts validate data contracts, DAG invariants, path scopes, baseline integrity, and completion evidence, but do not provide OS-level sandboxing or filesystem isolation. The host coding agent environment enforces actual permissions.
- Native multi-agent delegation depends entirely on whether the host coding agent provides and permits real sub-agent tools.
- Agensi marketplace approval is an external automated and human review gate and cannot be guaranteed by local checks alone.
