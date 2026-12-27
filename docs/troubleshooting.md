# Troubleshooting

## `agentdeck: command not found`
Ensure `~/.local/bin` (or your custom `--prefix/bin`) is in your `PATH`, or run `~/.local/bin/agentdeck doctor`.

## `Liquid Glass UI` not active in Herdr Desktop
Run:
```bash
herdr-app check "${XDG_CONFIG_HOME:-$HOME/.config}/herdr-app/mods/agentdeck-liquid-glass"
herdr-app do layout.switch '{"name":"agentdeck-liquid-glass"}'
```

## Worker shows `Needs you` on first run in a new folder
Codex and Antigravity require one-time manual Workspace Trust confirmation for brand-new directories. Click the card in the **Needs you** column to open the terminal and approve trust.

## `low_available_ram` or `max_active_agents`
AgentDeck queues new Workers automatically when available RAM drops below `2048 MiB` or active agents reach `4`. Release finished Workers (`agentdeck worker release <addr> --accepted`) or adjust limits in **AgentDeck Settings**.
