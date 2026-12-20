#!/usr/bin/python3
"""Monitor the configured external SSD and ask systemd to mount it."""
import json
import os
import re
import subprocess
import time
from pathlib import Path

CONFIG = Path("/etc/media-ssd-monitor.json")
settings = json.loads(CONFIG.read_text()) if CONFIG.exists() else {
    "uuid": "6A88719A56C6B987", "mountpoint": "/mnt/media"}
DEVICE = "/dev/disk/by-uuid/" + settings["uuid"]
MOUNT = settings["mountpoint"]
UNIT = subprocess.check_output(
    ["/usr/bin/systemd-escape", "--path", "--suffix=mount", MOUNT],
    text=True).strip()
STATUS = Path("/run/media-ssd-monitor/status.json")


def command(*args):
    try:
        return subprocess.run(["/usr/bin/systemctl", *args], capture_output=True,
                              text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"systemctl: {exc}", flush=True)
        return None


def device_number():
    try:
        device = os.stat(DEVICE)
        return f"{os.major(device.st_rdev)}:{os.minor(device.st_rdev)}"
    except OSError:
        return None


def mounted():
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        fields = line.split()
        if len(fields) < 10:
            continue
        path = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4])
        if path == MOUNT and " - " in line:
            return {"device": fields[2], "filesystem": line.split(" - ", 1)[1].split()[0]}
    return None


def publish(state, device, mount, detail=""):
    data = {"state": state, "device": device, "mountpoint": MOUNT,
            "mounted": mount, "detail": detail, "updated": int(time.time())}
    try:
        temp = STATUS.with_suffix(".tmp")
        temp.write_text(json.dumps(data) + "\n")
        temp.replace(STATUS)
    except OSError as exc:
        print(f"No se pudo escribir el estado: {exc}", flush=True)


def probe():
    try:
        filesystem = subprocess.run(
            ["/usr/sbin/blkid", "-s", "TYPE", "-o", "value", DEVICE],
            capture_output=True, text=True, timeout=5, check=False,
        ).stdout.strip()
        if filesystem not in ("ntfs", "ntfs3"):
            return 0
        result = subprocess.run(
            ["/usr/bin/ntfs-3g.probe", "--readwrite", DEVICE],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=10, check=False,
        )
        return result.returncode
    except (OSError, subprocess.TimeoutExpired):
        return None


def main():
    last_state = None
    last_device = None
    next_attempt = 0.0
    probe_due = 0.0
    probe_code = None
    failures = 0
    while True:
        device, mount = device_number(), mounted()
        now = time.monotonic()
        detail = ""
        if device is None:
            state = "disconnected"
            probe_due = 0
            probe_code = None
            next_attempt = 0
            failures = 0
            if mount and last_device and mount["device"] == last_device and now >= next_attempt:
                command("stop", "--no-block", UNIT)
                next_attempt = now + 5
        elif mount and mount["device"] == device and mount["filesystem"] != "autofs":
            state = "mounted"
            last_device = device
            next_attempt = 0
            failures = 0
        elif mount and mount["filesystem"] != "autofs":
            state = "mountpoint_busy"
            detail = "La ruta está ocupada por otro montaje."
        else:
            if now >= probe_due:
                probe_code = probe()
                probe_due = now + 30
            if probe_code in (14, 15):
                state = "needs_ntfs_repair"
                detail = ("NTFS hibernado." if probe_code == 14 else
                          "NTFS no se desmontó limpiamente. Comprueba el volumen con chkdsk.")
            elif probe_code not in (0, None):
                state = "device_error"
                detail = f"La comprobación NTFS devolvió el código {probe_code}."
            else:
                state = "waiting_for_mount"
                result = command("show", "-p", "ActiveState", "--value", UNIT)
                active = result.stdout.strip() if result else ""
                if active == "failed":
                    state = "mount_failed"
                    detail = f"Falló el montaje. Consulta journalctl -u {UNIT}."
            if state in ("waiting_for_mount", "mount_failed") and now >= next_attempt:
                result = command("show", "-p", "ActiveState", "--value", UNIT)
                active = result.stdout.strip() if result else ""
                if active not in ("activating", "deactivating"):
                    command("reset-failed", UNIT)
                    result = command("start", "--no-block", UNIT)
                    if result is None or result.returncode:
                        detail = "No se pudo solicitar el montaje; consulta el journal."
                    failures += 1
                next_attempt = now + min(300, 5 * 2 ** min(failures, 6))
        if device:
            last_device = device
        if state != last_state:
            print(f"SSD MEDIA: {state} {detail}", flush=True)
            last_state = state
        publish(state, device, mount, detail)
        time.sleep(3)


if __name__ == "__main__":
    main()
