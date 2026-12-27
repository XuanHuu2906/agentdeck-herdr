# Third-Party Notices, Provenance, and External Dependencies

AgentDeck is licensed under the Apache License 2.0.

## Provenance & Modified Upstream Patterns

- **`desktop/layouts/agentdeck-liquid-glass.json`:** Adapted from the layout
  node structure of Herdr Desktop's shipped `board` layout (column/row blocks,
  `tab: "active"` pane block, and references to Herdr's built-in `files` and
  `changes` mods), heavily modified for AgentDeck's Liquid Glass workspace.
- **`desktop/mods/agentdeck-liquid-glass/main.js`, `orchestrator/`, `mcp/`,
  31 SVG line icons, `docs/images/agentdeck-*.svg`, and
  `desktop/assets/agentdeck-aurora.png`:** Written and generated for AgentDeck.
  Upstream Herdr type declarations (`gpui-kit.d.ts`) are intentionally excluded
  from this repository.

## External Dependencies (Not Bundled)

AgentDeck does **not** bundle or redistribute the following external tools.
Users install and authenticate them separately under their own licenses:

- **Herdr Desktop (`herdr-app`)** and **Herdr Core (`hc`)** — terminal workspace
  and session runtime.
- **Python 3.10+** — standard library only (zero third-party PyPI dependencies).
- **Git** — local version control and worktree management.
- **AI CLI Providers (optional, user-supplied):**
  - Antigravity CLI (`agy`)
  - OpenAI Codex CLI (`codex`)
  - Claude Code CLI (`claude`, optional/unverified in `0.1.0-beta`)
- **Fonts (optional, system-installed):** JetBrains Mono, Inter. If not
  installed, Herdr Desktop falls back to system default fonts.
