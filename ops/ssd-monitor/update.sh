#!/bin/bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta como administrador."; exit 1; }
src="$(cd -- "$(dirname -- "$0")" && pwd)"
program=/usr/local/libexec/media-ssd-monitor.py
[[ -f "$program" ]] || { echo "No se encuentra el monitor instalado."; exit 1; }
/usr/bin/python3 -m py_compile "$src/media-ssd-monitor.py"
backup="$program.$(date +%Y%m%d-%H%M%S).bak"
cp -a "$program" "$backup"
install -m 755 -o root -g root "$src/media-ssd-monitor.py" "$program"
if ! systemctl restart media-ssd-monitor.service; then
    cp -a "$backup" "$program"
    systemctl restart media-ssd-monitor.service
    exit 1
fi
echo "Monitor actualizado. Copia anterior: $backup"
