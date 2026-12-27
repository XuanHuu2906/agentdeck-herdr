"""XDG-compliant portable path resolution for AgentDeck."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "agentdeck"
VERSION = "0.1.0-beta"


def package_root() -> Path:
    """Root of the installed or source `orchestrator/` directory."""
    return Path(__file__).resolve().parents[1]


def config_dir() -> Path:
    override = os.environ.get("AGENTDECK_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / APP_NAME


def data_dir() -> Path:
    override = os.environ.get("AGENTDECK_DATA_DIR")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base / APP_NAME


def state_dir() -> Path:
    override = os.environ.get("AGENTDECK_STATE_DIR")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / APP_NAME


def cache_dir() -> Path:
    override = os.environ.get("AGENTDECK_CACHE_DIR")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".cache"
    return base / APP_NAME


def herdr_app_dir() -> Path:
    override = os.environ.get("HERDR_APP_HOME")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "herdr-app"


def mcp_dir() -> Path:
    override = os.environ.get("AGENTDECK_MCP_DIR")
    if override:
        return Path(override).expanduser()
    installed = data_dir() / "mcp"
    if installed.is_dir():
        return installed
    repo_mcp = package_root().parent / "mcp"
    return repo_mcp


def policies_dir() -> Path:
    return package_root() / "policies"


def templates_dir() -> Path:
    return package_root() / "templates"


def defaults_dir() -> Path:
    return package_root() / "defaults"


def python_executable() -> str:
    return sys.executable or "python3"
