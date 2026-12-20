#!/bin/bash
set -u
echo '=== Registro de montaje ==='
journalctl -b -u mnt-media.mount --no-pager -n 60
echo '=== Mensajes del núcleo sobre NTFS ==='
dmesg | grep -iE 'ntfs|sdb1|I/O error' | tail -n 50 || true
echo '=== Comprobación NTFS sin escritura ==='
if command -v ntfsfix >/dev/null; then
    ntfsfix --no-action /dev/disk/by-uuid/6A88719A56C6B987 2>&1 || true
else
    echo 'ntfsfix no está instalado.'
fi
