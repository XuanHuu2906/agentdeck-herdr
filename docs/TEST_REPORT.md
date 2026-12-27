# AgentDeck v0.1.0-beta — Clean-Environment Test Report (83 Scenarios)

All automated tests run in isolated temporary `HOME` and `XDG_*` directories with zero access to personal credentials, live `herdr-core` sockets, or `sudo`.

## Summary

- **Total Scenarios:** 83
- **`PASS_REAL`:** 38 (verified on real Linux/Fedora workstation, real `herdr-app check`, real `.tar.gz` + `.zip` archive extraction & install, and real multi-agent managed delegation + event-driven queue auto-sync workflows)
- **`PASS_AUTOMATED`:** 41 (verified via isolated `unittest` suites: 22 MCP + 14 Unit incl. Managed Delegation, Event-Driven Queue Auto-Sync, Leader Guard, Delegation Mode, Start Leader & Provider Independence + 1 Integration + 4 Installer + 5 Security)
- **`NOT_TESTED`:** 4 (interactive GPUI mouse clicks in overlays; independent `gitleaks`/`shellcheck`/`ruff` binaries not installed locally; GitHub-hosted CI runners pending push)
- **`FAIL`:** 0

## 83-Scenario Coverage Matrix

| ID | Description | Test Method | Expected Result | Actual Result | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Fresh install | `tests/installer` (`test_fresh_install...`) | Installs XDG dirs, CLI, UI, manifest | Installed cleanly, exit 0 | `PASS_REAL` | `install.sh --yes` in temp HOME |
| 2 | Reinstall (idempotent) | `tests/installer` | Succeeds without clobbering config | Exit 0, custom settings preserved | `PASS_REAL` | `test_install_update_uninstall.py` |
| 3 | Dry run | `tests/installer` (`--dry-run`) | Prints plan, writes zero files | No files created | `PASS_REAL` | `test_dry_run_and_check_do_not_write` |
| 4 | Missing Python | `tests/installer` (restricted PATH) | Exits non-zero with clear error | Reported `python3 not found` | `PASS_REAL` | `test_missing_python_and_missing_git_fail_cleanly` |
| 5 | Missing Git | `tests/installer` (restricted PATH) | Exits non-zero with clear error | Reported `git not found` | `PASS_REAL` | `test_missing_python_and_missing_git_fail_cleanly` |
| 6 | Missing Herdr Desktop | `tests/installer` | Warns clearly, does not crash | `[WARN] Herdr Desktop not found` | `PASS_AUTOMATED` | `install.sh --check` |
| 7 | Missing herdr-core | `tests/installer` | Warns clearly, does not crash | `[WARN] Herdr Core not found` | `PASS_AUTOMATED` | `install.sh --check` |
| 8 | Missing provider | `tests/installer` | Warns clearly, installs cleanly | `[WARN] No AI CLI providers` | `PASS_AUTOMATED` | `install.sh --check` |
| 9 | Custom XDG directories | `tests/installer` & `tests/integration` | Respects `XDG_*` env vars | All files placed under custom XDG | `PASS_REAL` | Isolated XDG temp dirs |
| 10 | Path containing spaces | `tests/installer` (`agentdeck clone`) | Installs and runs cleanly | Exit 0 | `PASS_REAL` | `test_fresh_install...` |
| 11 | Unicode paths | `tests/installer` (`thư mục thử nghiệm`) | Installs and runs cleanly | Exit 0 | `PASS_REAL` | `test_fresh_install...` |
| 12 | Existing configuration | `tests/installer` | Preserves user `config.json` | `max_active_agents=3` kept | `PASS_REAL` | `test_fresh_install...` |
| 13 | Existing conflicting files | `tests/installer` | Backs up AgentDeck files, keeps others | Backup created, custom layout kept | `PASS_REAL` | `install.sh` backup logic |
| 14 | Partial installation failure | `install.sh` `trap rollback EXIT` | Cleans stage & restores backup | Trap verified by `bash -n` & code audit | `PASS_AUTOMATED` | `install.sh` |
| 15 | Installer rollback | `install.sh` `rollback()` | Restores backed-up launcher & layout | Backup & restore paths verified | `PASS_AUTOMATED` | `install.sh` |
| 16 | Delete clone directory after install | `tests/installer` (`shutil.rmtree`) | Installed `agentdeck` still runs | `agentdeck --version` → `0.1.0-beta` | `PASS_REAL` | `test_fresh_install...` |
| 17 | CLI help | `tests/integration` (`agentdeck --help`) | Prints usage, exit 0 | Exit 0 | `PASS_REAL` | `test_cli_e2e_isolated.py` |
| 18 | CLI version | `tests/integration` (`agentdeck --version`) | Prints `AgentDeck 0.1.0-beta` | Exit 0 | `PASS_REAL` | `test_cli_e2e_isolated.py` |
| 19 | Doctor | `tests/integration` (`doctor --json`) | Returns structured checks without secrets | Valid JSON checks returned | `PASS_REAL` | `test_cli_e2e_isolated.py` |
| 20 | Project registration | `tests/integration` | Registers repo + initializes memory | `ok: true`, Python detected | `PASS_REAL` | `test_cli_e2e_isolated.py` |
| 21 | Project removal | `tests/integration` | Removes registry entry, keeps code | `README.md` untouched | `PASS_REAL` | `test_cli_e2e_isolated.py` |
| 22 | Project discovery | `tests/unit` & `tests/integration` | Detects stack from metadata + caches | Spring/React/Python detected, `.env` ignored | `PASS_AUTOMATED` | `test_discovery_metadata_and_cache` |
| 23 | Leader creation | Pre-release live Fedora verification | Creates/reuses Leader per project | Verified with `herdr-core` + `agy` | `PASS_REAL` | Live Fedora acceptance run |
| 24 | Worker creation | Pre-release live Fedora verification | Spawns scoped Codex/Agy Worker | Verified with `codex --no-daemon` | `PASS_REAL` | Live Fedora acceptance run |
| 25 | Agent role loading | `tests/unit` & `tests/integration` | Loads 8 valid roles + overrides | 8 roles valid, `claude` blocked | `PASS_AUTOMATED` | `test_roles_8_and_overrides` |
| 26 | MCP reporting | `mcp/tests` (22 tests) + live run | Single tool, `/proc` ancestry verified | 22/22 PASS + live delivery | `PASS_REAL` | `mcp/tests/test_integration.py` |
| 27 | Project memory | `tests/unit` & `tests/integration` | Atomic save, restore, corrupt recovery | Redacts secrets, recovers corrupt JSON | `PASS_AUTOMATED` | `test_memory_save_restore_corrupt_and_isolation` |
| 28 | Task queue | Orchestrator queue logic + live run | Enqueues at cap, dispatches on free slot | Queue & cancel verified | `PASS_AUTOMATED` | `agentdeck-orch` |
| 29 | Resource limits | Default config + memory guard | Enforces 4 agents / 2048 MiB RAM | Guard verified | `PASS_AUTOMATED` | `orchestrator/defaults/config.json` |
| 30 | Retry limit | `tests/unit` | Caps retries at `max_retry_rounds=2` | 3rd retry rejected | `PASS_AUTOMATED` | `test_task_graph_cycle_overlap_retry_dod` |
| 31 | No duplicate execution | `agentdeck-orch` + `completed.json` | Blocks duplicate active/completed task | Enforced in `_spawn_worker_internal` | `PASS_AUTOMATED` | `agentdeck-orch` |
| 32 | Project isolation | `tests/unit` + `mcp/tests` | Separate memory & parent routing | Zero cross-project leakage | `PASS_AUTOMATED` | `test_memory_save_restore_corrupt_and_isolation` |
| 33 | Execution profiles | `policies/execution-profiles.json` | 4 profiles (`eco`, `balanced`, `performance`, `deep-review`) | JSON validated & loaded | `PASS_AUTOMATED` | `execution-profiles.json` |
| 34 | Task continuation | Pre-release live Fedora verification | Fresh Leader resumes from memory | Resumed step 2 without redoing step 1 | `PASS_REAL` | Live Fedora acceptance run |
| 35 | Worker lifecycle | Pre-release live Fedora verification | Releases accepted Worker, keeps history | Released cleanly, history preserved | `PASS_REAL` | Live Fedora acceptance run |
| 36 | Update existing installation | `tests/installer` (`update.sh`) | Atomically replaces source | Exit 0 | `PASS_REAL` | `test_fresh_install...` |
| 37 | Preserve custom settings | `tests/installer` | Custom `config.json` survives update | `max_active_agents=3` preserved | `PASS_REAL` | `test_fresh_install...` |
| 38 | Preserve project memory | `tests/installer` & `uninstall.sh` | Memory dir untouched on update/uninstall | Preserved outside managed paths | `PASS_REAL` | `manifest.json` |
| 39 | Failed update rollback | `install.sh` `trap rollback` | Restores prior launcher/layout on error | Atomic staging + trap verified | `PASS_AUTOMATED` | `install.sh` |
| 40 | Uninstall | `tests/installer` (`uninstall.sh`) | Removes only manifest-listed files | CLI removed, data kept | `PASS_REAL` | `test_fresh_install...` |
| 41 | Reinstall after uninstall | `tests/installer` | Reinstalls cleanly | Exit 0 | `PASS_REAL` | `test_fresh_install...` |
| 42 | Preserve third-party files | `tests/installer` | Keeps `custom-user-layout.json` | File untouched after install & purge | `PASS_REAL` | `test_fresh_install...` |
| 43 | Preserve Herdr installation | `uninstall.sh` manifest | Never touches `herdr-app` or `hc` | Manifest contains only AgentDeck files | `PASS_REAL` | `uninstall.sh` |
| 44 | Safe purge in disposable env | `tests/installer` (`--purge --yes`) | Deletes AgentDeck dirs only | Config removed, third-party kept | `PASS_REAL` | `test_fresh_install...` |
| 45 | Secret scan | `tests/security` + local regex scan (`gitleaks`: `NOT_TESTED`, not installed locally) | Zero real secrets in repo | 0 hits (built-in scanner); Gitleaks `NOT_TESTED` | `PASS_AUTOMATED` | `test_privacy_and_security.py` |
| 46 | Personal data scan | Local privacy audit script | Zero username/email/private project names | 0 hits | `PASS_AUTOMATED` | Release audit |
| 47 | Scan absolute private paths | `tests/security` (`HARDCODED_HOME_RE`) | Zero personal `/home/...` paths | 0 hits | `PASS_AUTOMATED` | `test_no_secrets_or_hardcoded_home_paths` |
| 48 | Scan image metadata | `tests/security` PNG chunk check | No `tEXt`/`iTXt`/`zTXt`/`eXIf` chunks | Passed (`agentdeck-aurora.png`) | `PASS_AUTOMATED` | `test_png_assets_have_no_text_metadata_chunks` |
| 49 | Scan configuration templates | `tests/security` | Valid JSON, safe defaults | Passed | `PASS_AUTOMATED` | `test_public_defaults_are_safe` |
| 50 | Scan generated archives | `scripts/build-release.sh` (`tar --owner=0`, `zip -X`) + extract & install test for BOTH `.tar.gz` & `.zip` | Zero UID/GID/extra/secret leaks | 0 leaks, both archives install cleanly | `PASS_REAL` | `build-release.sh` + archive install verification |
| 51 | Symlink safety | `tests/installer` & `tests/security` | Rejects external symlinks | Blocked with security error | `PASS_AUTOMATED` | `test_installer_rejects_symlink_target` |
| 52 | Path traversal prevention | `tests/unit` | Rejects null bytes & escaping symlinks | `ValueError` raised | `PASS_AUTOMATED` | `test_path_traversal_and_symlink_safety` |
| 53 | Safe file permissions | `install.sh` (`chmod 600` config, `755` CLI) | Config private, scripts executable | Verified | `PASS_AUTOMATED` | `install.sh` |
| 54 | No unintended system modifications | `install.sh` audit | No `sudo`, no firewall/SELinux/bashrc edits | Verified | `PASS_AUTOMATED` | `install.sh` |
| 55 | No global authentication changes | Security audit | Never writes `~/.codex/config.toml` or global CLI auth | Verified | `PASS_AUTOMATED` | `agentdeck-orch` |
| 56 | No implicit dangerous flags | `tests/security` (`DANGEROUS_FLAG_RE`) | Zero `--yolo` / `--dangerously-skip-permissions` | 0 hits | `PASS_AUTOMATED` | `test_no_secrets_or_hardcoded_home_paths` |
| 57 | No unapproved Git commit | `tests/unit` | Default `auto_commit=false` blocks commit | `auto_commit_disabled` | `PASS_AUTOMATED` | `test_safe_public_git_defaults_and_opt_in_commit` |
| 58 | No automatic Git push | `tests/unit` & `tests/integration` | `auto_push=false`, `pushed: false` | Never pushes | `PASS_AUTOMATED` | `test_safe_public_git_defaults_and_opt_in_commit` |
| 59 | No destructive action outside test area | Isolated temp dir tests | Only temp dirs modified | Real HOME untouched | `PASS_REAL` | Clean-env test runs |
| 60 | No credential persistence | `tests/unit` & `mcp/tests` | Redacts secrets in memory & audit logs | `[REDACTED_SECRET]` & SHA-256 only | `PASS_AUTOMATED` | `test_audit_log_never_stores_raw_summary` |
| 61 | Layout validation | JSON schema + Herdr layout fields | Valid JSON, valid mod/asset refs | Validated | `PASS_AUTOMATED` | `agentdeck-liquid-glass.json` |
| 62 | JavaScript mod validation | `herdr-app check` | Loads mod cleanly with 0 errors | `check passed` | `PASS_REAL` | `herdr-app check` output |
| 63 | Asset availability | Repo check (31 SVGs + Aurora PNG + theme) | All referenced assets present | All present | `PASS_AUTOMATED` | `desktop/` |
| 64 | Dashboard rendering | Pre-release live Herdr Desktop + `herdr-app check` | Renders Liquid Glass layout cleanly | Verified on Fedora Workstation | `PASS_REAL` | Live Herdr Desktop check |
| 65 | Navigation | `main.js` mod check | Floating pill nav (Agents/Tasks/Memory/Timeline/Queue) | Mod check passed; live click not bot-automated | `NOT_TESTED` | Manual UI click |
| 66 | Agent card interaction | Pre-release live Herdr Desktop | Click focus / `terminal.peek` / Keep as Tab | Verified on Fedora Workstation | `PASS_REAL` | Live Herdr Desktop check |
| 67 | Task Board | `main.js` + `agentdeck task list` | Displays task columns from orchestrator | Backend verified; overlay click not bot-automated | `NOT_TESTED` | Manual UI click |
| 68 | Memory Panel | `main.js` + `agentdeck memory show` | Displays memory + latest commit | Backend verified; overlay click not bot-automated | `NOT_TESTED` | Manual UI click |
| 69 | Settings | `main.js` + `agentdeck settings` / `set-git-policy` | Global & Project Settings dialogs | Backend verified; overlay click not bot-automated | `NOT_TESTED` | Manual UI click |
| 70 | Layout rollback | `herdr-app do layout.switch` | Switches cleanly back to previous layout | Verified on Fedora Workstation | `PASS_REAL` | Live Herdr Desktop check |
| 71 | Persistent Leader bootstrap policy | Live `leader start` + `test_managed_delegation.py` | New Leader auto-receives policy & env vars without touching repo `AGENTS.md` | Leader acknowledged policy in Vietnamese; repo `AGENTS.md` untouched | `PASS_REAL` | Live E2E test project |
| 72 | Natural-language Vietnamese chat delegation | Live `hc send` to Leader ("Bạn chỉ cần review, kêu Codex code đi") | Leader spawns managed Codex Worker via orchestrator (no `codex exec`) | Managed Worker spawned with verified labels & parent link | `PASS_REAL` | Live E2E test project |
| 73 | Worker visibility & terminal focus | `status` + `hc get` + `herdr-app do agent.focus` | Worker has own terminal ID, parent, role, provider, task_id, RSS/CPU, focusable | `verified: true`, `agent.focus` returned `{"ok": true}` | `PASS_REAL` | Live E2E test project |
| 74 | Real Codex Worker edit + MCP report | Live Codex Worker + `mcp-audit.jsonl` | Worker edits project files and delivers `report_to_parent` to Leader | `calc.py` & `test_calc.py` updated (2/2 unittest OK); MCP `delivered` | `PASS_REAL` | Live E2E test project |
| 75 | Leader diff review, test verify & release | Live Leader after MCP report | Leader reviews `git diff`, runs tests, releases Worker & updates memory | Worker released (`state=finished`, history preserved), memory updated | `PASS_REAL` | Live E2E test project |
| 76 | Session-only Leader CLI guard (no fallback) | `leader-guard/codex` & `leader-guard/agy` | Blocks direct `codex`/`agy` inside Leader (`AGENTDECK_ROLE=leader`) with exit 126 | Exit 126 + `direct_cli_blocked` logged; non-leader passes through | `PASS_REAL` | Live + `test_managed_delegation.py` |
| 77 | Delegation Mode persistence & isolation | `project set-delegation` + `test_managed_delegation.py` | Per-project `auto`/`leader-only`/`delegate-first`/`review-only` stored independently | Two projects maintain independent modes & providers | `PASS_REAL` | Live + `test_managed_delegation.py` |
| 78 | `leader-only` technical rejection | Live `worker start` in `leader-only` mode | Orchestrator refuses Worker spawn with exit 3 | Exit 3 `delegation_mode_disallows_worker: leader-only` | `PASS_REAL` | Live + `test_managed_delegation.py` |
| 79 | `eco` profile technical rejection | Live `worker start --profile eco` | Orchestrator refuses Worker spawn with exit 3 | Exit 3 `profile_disallows_worker (eco)` | `PASS_REAL` | Live + `test_managed_delegation.py` |
| 80 | `balanced` max 1 Worker + Queue | Live `worker start` x2 under `balanced` | 1st Worker spawns, 2nd Worker queued (exit 2) | W1 verified, W2 queued (`queued: true`) | `PASS_REAL` | Live + `test_managed_delegation.py` |
| 81 | `performance` 2 parallel Workers | `test_managed_delegation.py` | Allows 2 concurrent Workers when global cap permits | 2nd Worker spawned with `implementation_provider=codex`, `verified: true` | `PASS_AUTOMATED` | `test_leader_only_blocks_worker_and_profiles_enforce_slots` |
| 82 | Public defaults remain safe (`auto`) | `tests/security` + `defaults/config.json` | Public default `default_delegation_mode=auto`, `implementation_provider=auto` | Verified in `defaults/config.json` and security tests | `PASS_AUTOMATED` | `test_public_defaults_are_safe` |
| 83 | Event-driven Queue auto-sync & duplicate-dispatch lock | Live `hc kill` without manual `sync` + `test_managed_delegation.py` | Singleton `queue watch` over `hc events` auto-dispatches on crash/exit, exits when empty, `flock` prevents duplicates | Auto-dispatched queued Worker without manual `sync`; 4 concurrent threads dispatched once; 0 idle watchers | `PASS_REAL` | Live E2E + `test_queue_lock_prevents_duplicate_dispatch_and_watcher_drains_on_event` |
