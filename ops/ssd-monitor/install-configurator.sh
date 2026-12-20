#!/bin/bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo."; exit 1; }
src="$(cd -- "$(dirname -- "$0")" && pwd)"
[[ -f /usr/local/libexec/media-ssd-monitor.py ]] || { echo "Monitor no instalado."; exit 1; }
python3 -m py_compile "$src/configure.py" "$src/media-ssd-monitor.py"
install -d -m 755 /usr/local/libexec
install -o root -g root -m 755 "$src/configure.py" /usr/local/libexec/media-ssd-configure
bash "$src/update.sh"
echo "Configurador instalado. No se ha desmontado ningún volumen ni cambiado fstab."
