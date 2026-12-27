# Supported Providers

AgentDeck integrates with external AI CLIs installed and authenticated by the user:

- **Antigravity CLI (`agy`):** Supported for Leaders and Workers (`--no-server` isolates each session from shared daemons).
- **OpenAI Codex CLI (`codex`):** Supported for Workers and Read-Only Reviewers (`--no-daemon -a on-request`, preserving default sandbox).
- **Claude Code (`claude`):** Optional; rejected by default until authenticated.

## Using a Single Provider

You do not need both providers:
- **Antigravity only:** Use `agentdeck role set-provider <role> antigravity`.
- **Codex only:** Use `codex` for Workers/Reviewers and configure your preferred Leader CLI.

## Opt-In Scoped MCP Auto-Reporting

By default (`mcp.auto_reporting = false`), every `report_to_parent` call prompts for manual approval. To allow Workers to send status reports automatically to their verified parent Leader without enabling any other tools, set `"mcp": {"auto_reporting": true}` in `config.json`.
