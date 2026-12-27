# Configuration

Global user settings live at `${XDG_CONFIG_HOME:-~/.config}/agentdeck/config.json`.

## Safe Public Defaults

```json
{
  "default_profile": "balanced",
  "limits": {
    "max_active_agents": 4,
    "max_active_projects": 2,
    "max_workers_per_project": 1,
    "max_retry_rounds": 2
  },
  "memory_guard": {
    "min_available_ram_mb": 2048,
    "max_swap_used_percent": 90,
    "max_psi_some_avg10": 25.0
  },
  "mcp": {
    "auto_reporting": false
  },
  "git_policy": {
    "auto_commit": false,
    "auto_push": false,
    "auto_merge": false,
    "auto_deploy": false,
    "commit_convention": "conventional",
    "review_before_commit": true,
    "test_before_commit": true
  },
  "telemetry": false
}
```

## Per-Project Overrides

Override execution profile or Git policy for a single project without affecting others:

```bash
agentdeck project set-profile atlas-api performance
agentdeck project set-git-policy atlas-api --auto-commit true --auto-push false
```

You can also edit these settings visually via right-click → **Project Settings** in Liquid Glass.
