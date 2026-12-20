from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any


DEFAULTS: dict[str, Any] = {
    "ui": {"fullscreen": True, "accent": "#88a9ff"},
    "apps": {
        "moonlight": ["flatpak", "run", "com.moonlight_stream.Moonlight"],
        "jellyfin_url": "http://media-srv:8096",
        "bluetooth": ["blueman-manager"],
        "settings": ["xfce4-settings-manager"],
    },
    "system": {
        "poweroff": ["pkexec", "systemctl", "poweroff"],
        "reboot": ["pkexec", "systemctl", "reboot"],
    },
}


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
