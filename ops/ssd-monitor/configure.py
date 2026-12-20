#!/usr/bin/python3
"""Root-only configuration helper. Install root-owned in /usr/local/libexec."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path


def main():
    if os.geteuid() != 0:
        raise SystemExit("Administrator privileges required")
    data = json.loads(sys.stdin.read(4096))
    uuid, mount = data["uuid"], data["mountpoint"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,127}", uuid) or not re.fullmatch(r"/mnt/[A-Za-z0-9_-]+", mount):
        raise SystemExit("Invalid UUID or mount point")
    config = Path("/etc/media-ssd-monitor.json")
    fstab = Path("/etc/fstab")
    previous = json.loads(config.read_text()) if config.exists() else None
    old_mount = previous["mountpoint"] if previous else None
    if previous and (uuid, mount) != (previous["uuid"], old_mount) and subprocess.run(
        ["findmnt", "-rn", "--mountpoint", old_mount], stdout=subprocess.DEVNULL
    ).returncode == 0:
        raise SystemExit("Unmount the previous volume before changing it")
    lines = fstab.read_text().splitlines(keepends=True)
    old_source = "UUID=" + previous["uuid"] if previous else None
    matches = []
    for i, line in enumerate(lines):
        fields = line.split()
        if not fields or fields[0].startswith("#"):
            continue
        if fields[0] == old_source and len(fields) >= 3 and fields[1] == old_mount:
            matches.append(i)
        elif len(fields) >= 2 and (fields[0] == "UUID=" + uuid or fields[1] == mount):
            raise SystemExit("The requested volume or mount point already exists in fstab")
    if len(matches) > 1:
        raise SystemExit("Duplicate existing entries in fstab")
    filesystem = subprocess.check_output(
        ["blkid", "-s", "TYPE", "-o", "value", "/dev/disk/by-uuid/" + uuid], text=True
    ).strip()
    if not re.fullmatch(r"[a-zA-Z0-9_+-]+", filesystem) or filesystem in ("swap", "crypto_LUKS", "LVM2_member"):
        raise SystemExit("Unsupported filesystem")
    options = "defaults,noauto,x-systemd.device-bound"
    if filesystem in ("ntfs", "ntfs3", "vfat", "exfat"):
        uid = int(os.environ.get("SUDO_UID", os.getuid()))
        gid = int(os.environ.get("SUDO_GID", os.getgid()))
        options += f",uid={uid},gid={gid},umask=0022"
    driver = "ntfs3" if filesystem == "ntfs" else filesystem
    entry = f"UUID={uuid} {mount} {driver} {options} 0 0\n"
    if matches:
        lines[matches[0]] = entry
    else:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(entry)
    backup = fstab.with_name(f"fstab.media-ssd-config.{time.time_ns()}.bak")
    backup.write_bytes(fstab.read_bytes())
    old_config = config.read_bytes() if config.exists() else None
    try:
        fstab.write_text("".join(lines))
        config.write_text(json.dumps({"uuid": uuid, "mountpoint": mount}, indent=2) + "\n")
        os.chmod(config, 0o644)
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "restart", "media-ssd-monitor.service"], check=True)
    except Exception:
        fstab.write_bytes(backup.read_bytes())
        if old_config is None:
            config.unlink(missing_ok=True)
        else:
            config.write_bytes(old_config)
        subprocess.run(["systemctl", "daemon-reload"])
        subprocess.run(["systemctl", "restart", "media-ssd-monitor.service"])
        raise
    print(f"Configuration saved. Backup: {backup}")


if __name__ == "__main__":
    main()
