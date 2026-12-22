"""Blocking host queries. Call from a worker, never from a widget callback."""
import getpass
from pathlib import Path
import re
import socket
import subprocess


def network_identity() -> tuple[str, str]:
    hostname_user = f"{socket.gethostname()} - {getpass.getuser()}"
    adapter_detail = "Sin conexión de red"
    try:
        route = subprocess.run(
            ["ip", "-o", "route", "get", "1.1.1.1"],
            capture_output=True, text=True, timeout=1, check=False,
        ).stdout.split()
        adapter = route[route.index("dev") + 1]
        address = route[route.index("src") + 1]
        if adapter.startswith(("wl", "wlan")):
            kind = "Wi-Fi"
        elif adapter.startswith(("en", "eth")):
            kind = "Ethernet"
        else:
            kind = "Red"
        adapter_detail = f"{address}  ·  {kind} ({adapter})"
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        pass
    return hostname_user, adapter_detail


def xbox_battery() -> int | None:
    try:
        devices = subprocess.run(
            ["bluetoothctl", "devices", "Connected"],
            capture_output=True, text=True, timeout=2, check=False,
        ).stdout.splitlines()
        for line in devices:
            parts = line.split(maxsplit=2)
            if len(parts) < 3 or "xbox" not in parts[2].lower():
                continue
            info = subprocess.run(
                ["bluetoothctl", "info", parts[1]],
                capture_output=True, text=True, timeout=2, check=False,
            ).stdout
            match = re.search(
                r"Battery Percentage:\s*(?:0x([0-9a-fA-F]+)\s*)?(?:\((\d{1,3})\))?",
                info,
            )
            if match and (match.group(2) or match.group(1)):
                value = int(match.group(2)) if match.group(2) else int(match.group(1), 16)
                return max(0, min(100, value))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass

    try:
        devices = subprocess.run(
            ["upower", "-e"], capture_output=True, text=True, timeout=2, check=False,
        ).stdout.splitlines()
        for device in devices:
            details = subprocess.run(
                ["upower", "-i", device], capture_output=True, text=True, timeout=2, check=False,
            ).stdout
            if not re.search(r"xbox|controller|gamepad", details, re.IGNORECASE):
                continue
            match = re.search(r"percentage:\s*(\d{1,3})%", details, re.IGNORECASE)
            if match:
                return max(0, min(100, int(match.group(1))))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass

    try:
        for supply in Path("/sys/class/power_supply").glob("*"):
            details = [supply.name]
            for field in ("model_name", "name"):
                value = supply / field
                if value.exists():
                    details.append(value.read_text(errors="ignore"))
            identity = " ".join(details).lower()
            if not any(term in identity for term in ("xbox", "controller", "gamepad", "045e")):
                continue
            capacity = supply / "capacity"
            if capacity.exists():
                return max(0, min(100, int(capacity.read_text().strip())))
    except (OSError, ValueError):
        pass
    return None
