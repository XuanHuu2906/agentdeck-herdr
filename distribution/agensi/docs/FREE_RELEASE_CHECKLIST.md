# AgentDeck Free (`v0.1.3`) — Agensi Release Checklist

## Package Structure and Limits

- [x] `SKILL.md` located at the root of the ZIP archive with valid YAML frontmatter (`name` and `description`), explicit fail-closed script rules, `v1.2` schema contracts, and Agensi text-delivery instructions.
- [x] Total archive size is `44,007` bytes (well below both the 5 MB and 50 MB limits).
- [x] Total file count is `18` text files (well below both the 100-file and 1,000-file limits).
- [x] All five Python helper scripts are standalone, Python 3.10+ stdlib-only, have zero sibling imports, and are strictly under 20,000 bytes each (`13,986`–`19,971` bytes).
- [x] No binaries, images, PDFs, symlinks, `.git`, `__pycache__`, or bundled dependency trees in the ZIP.

## Security, Hardening, and Compliance

- [x] All audit findings closed and regression-tested: `A01`–`A10`, `B01`–`B10`, and `C01`–`C04`.
- [x] Zero secret patterns, API keys, private keys, or personal home directory paths in the package.
- [x] Zero network imports, zero `eval`/`exec`, zero `shell=True`, zero remote code downloads; Git read-only commands disable `core.fsmonitor`, hooks, and renames (`--no-renames`) and use `--full-name` for subdirectory index integrity.
- [x] Listing copy contains truthful permission disclosures and honest enforcement boundaries, with no external download redirects or outside paid promotions.

## Licensing and Attribution

- [x] `LICENSE` (Apache-2.0), `NOTICE`, and `THIRD_PARTY_NOTICES.md` included in the ZIP root.
- [x] Source provenance from the open-source AgentDeck repository preserved accurately.
- [ ] Confirm Agensi marketplace terms have no licensing conflict with Apache-2.0 before clicking publish.

## Verification and Submission Readiness

- [x] All 46 Agensi Free QA + hardening tests pass (`22` original + `10` A01–A10 + `10` B01–B10 + `4` C01–C04).
- [x] All 46 existing AgentDeck regression tests pass (`make test`) with zero regressions (`92/92` local tests PASS).
- [x] Deterministic `v0.1.3` build verified twice with identical SHA-256 (`ce307d8c196a63b2a6f0be994b0dd7456b8920b6ca8340c916db15831645768e`).
- [x] Extracted `v0.1.3` ZIP smoke probes for C01–C04 and live native smoke tests on Codex (`--subagents` and `--no-subagents`) and Antigravity (`invoke_subagent`) passed.
- [ ] Upload `dist/agensi/agentdeck-orchestrator-free-v0.1.3.zip` for Agensi review (and test live Agensi MCP delivery once private/draft preview is available).
