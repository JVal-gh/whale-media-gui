#!/bin/bash
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "Ejecuta como administrador."; exit 1; }
src="$(cd -- "$(dirname -- "$0")" && pwd)"
unit=/etc/systemd/system/media-ssd-monitor.service
program=/usr/local/libexec/media-ssd-monitor.py
[[ ! -e "$unit" && ! -e "$program" ]] || { echo "El monitor ya existe; revisa la instalación."; exit 1; }

fstype="$(findmnt -rn --mountpoint /mnt/media -o FSTYPE || true)"
[[ -z "$fstype" || "$fstype" == autofs ]] || {
    echo "La ruta ya tiene un montaje activo. No se interrumpe."; exit 1;
}

backup="/etc/fstab.media-ssd.$(date +%Y%m%d-%H%M%S).bak"
cp -a /etc/fstab "$backup"
echo "Copia de fstab: $backup"

# Validate the exact entry before changing it.
/usr/bin/python3 - <<'PY'
from pathlib import Path
import re
import os
p = Path("/etc/fstab")
lines = p.read_text().splitlines(keepends=True)
matches = []
for i, line in enumerate(lines):
    fields = line.split()
    if fields and fields[0] == "UUID=6A88719A56C6B987" and len(fields) >= 4:
        if fields[1:3] != ["/mnt/media", "ntfs3"]:
            raise SystemExit("La entrada del SSD no coincide con la esperada.")
        matches.append(i)
if len(matches) != 1:
    raise SystemExit("Debe existir una sola entrada fstab para el SSD.")
i = matches[0]
def options(m):
    opts = [v for v in m.group(2).split(",") if v not in
            ("auto", "noauto", "x-systemd.automount", "x-systemd.device-bound")]
    return m.group(1) + ",".join(opts + ["noauto", "x-systemd.device-bound"])
lines[i], count = re.subn(r"^(\s*\S+\s+\S+\s+\S+\s+)(\S+)", options, lines[i], count=1)
if count != 1:
    raise SystemExit("No se pudieron actualizar las opciones.")
temp = p.with_name("fstab.media-ssd.tmp")
stat = p.stat()
temp.write_text("".join(lines))
os.chmod(temp, stat.st_mode & 0o777)
os.chown(temp, stat.st_uid, stat.st_gid)
os.replace(temp, p)
PY

rollback() {
    echo "Error de instalación. Restaurando fstab desde $backup."
    systemctl disable --now media-ssd-monitor.service 2>/dev/null || true
    cp -a "$backup" /etc/fstab
    systemctl daemon-reload || true
}
trap rollback ERR
systemctl stop mnt-media.automount
systemctl reset-failed mnt-media.automount mnt-media.mount || true
install -d -m 755 /usr/local/libexec
install -m 755 -o root -g root "$src/media-ssd-monitor.py" "$program"
install -m 644 -o root -g root "$src/media-ssd-monitor.service" "$unit"
systemctl daemon-reload
systemctl enable --now media-ssd-monitor.service
trap - ERR
echo "Monitor instalado. Estado en /run/media-ssd-monitor/status.json"
