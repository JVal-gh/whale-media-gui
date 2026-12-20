"""Passive Xbox connection monitor. Never grabs input from the active session."""
import json
import os
from pathlib import Path
import signal
import time


def connected_controllers():
    devices = []
    for event in sorted(Path("/sys/class/input").glob("event*")):
        try:
            device = event / "device"
            name = (device / "name").read_text().strip()
            vendor = (device / "id/vendor").read_text().strip().lower()
            if "xbox" in name.lower() or vendor == "045e" and "controller" in name.lower():
                devices.append({"device": "/dev/input/" + event.name, "name": name})
        except OSError:
            continue
    return devices


def main():
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "whale-controller"
    runtime.mkdir(parents=True, exist_ok=True)
    status = runtime / "status.json"
    running = True

    def stop(signum, frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    previous = None
    while running:
        devices = connected_controllers()
        if devices != previous:
            temporary = runtime / "status.tmp"
            temporary.write_text(json.dumps({"controllers": devices}), encoding="utf-8")
            temporary.replace(status)
            previous = devices
        time.sleep(2)


if __name__ == "__main__":
    main()
