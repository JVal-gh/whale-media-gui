from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any


DEFAULT_MOONLIGHT_UI_SCALE = 1.35


DEFAULTS: dict[str, Any] = {
    "ui": {"fullscreen": True, "accent": "#88a9ff"},
    "apps": {
        "moonlight": ["flatpak", "run", "com.moonlight_stream.Moonlight"],
        "moonlight_scale": DEFAULT_MOONLIGHT_UI_SCALE,
        "jellyfin_url": "http://localhost:8096",
        "bluetooth": ["blueman-manager"],
        "settings": ["xfce4-settings-manager"],
    },
    "system": {
        "poweroff": ["/usr/bin/systemctl", "poweroff"],
        "reboot": ["/usr/bin/systemctl", "reboot"],
    },
    "updates": {
        "repo": "JVal-gh/whale-media-gui",
        "channel": "releases",
        "branch": "refactor/stability",
    },
}


def moonlight_ui_scale(config: dict[str, Any] | None = None) -> float:
    raw = (config or {}).get("apps", {}).get("moonlight_scale", DEFAULT_MOONLIGHT_UI_SCALE)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return DEFAULT_MOONLIGHT_UI_SCALE
    return max(0.75, min(2.5, value))


def load_config(path: str | None) -> dict[str, Any]:
    config = {section: values.copy() for section, values in DEFAULTS.items()}
    if not path:
        return config
    with Path(path).expanduser().open("rb") as stream:
        supplied = tomllib.load(stream)
    for section, values in supplied.items():
        if section in config and isinstance(values, dict):
            config[section].update(values)
    return config
