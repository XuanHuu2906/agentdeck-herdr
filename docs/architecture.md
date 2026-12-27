# Architecture

AgentDeck is organized into four loosely coupled layers:

1. **Session Runtime (`herdr-core` / `hc`, external):** Owns PTYs, OSC 7501 status reporting, and inter-terminal messaging.
2. **Parent-Report MCP (`mcp/herdr_parent_report_mcp`):** Local stdio MCP server exposing only `report_to_parent`. Verifies caller identity via Linux `/proc/<pid>/stat` ancestry + `starttime` monotonicity against `herdr-core`, enforces rate limits and deduplication, and logs only SHA-256 metadata.
3. **Orchestrator (`orchestrator/orch_lib` & `agentdeck` CLI):** Manages project registration, metadata-only stack discovery, persistent Project Memory, 8 specialized roles, dependency-checked Task Graph, resource/RAM/PSI budgeting, event-driven queue dispatch, and opt-in safe local commits.
4. **Liquid Glass Desktop Mod (`desktop/mods/agentdeck-liquid-glass`):** GPUI JavaScript mod invoking the `agentdeck` CLI with explicit argument arrays (never shell string concatenation).
