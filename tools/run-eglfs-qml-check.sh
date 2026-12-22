#!/usr/bin/env bash
set -euo pipefail

# Ejecutar directamente desde una consola física (tty3) del NUC con permiso DRM master.
# Guarda el resultado en /tmp/eglfs-qml-check.log.

SRC_DIR="${1:-/tmp/whale-src-0013}"
SCRIPT="${2:-/tmp/bench-0013-details.py}"
LOG_FILE="/tmp/eglfs-qml-check.log"

if [[ ! -d "$SRC_DIR/media_center" ]]; then
  echo "ERROR: No se encontró $SRC_DIR/media_center" >&2
  exit 1
fi

if [[ ! -f "$SCRIPT" ]]; then
  echo "ERROR: No se encontró $SCRIPT" >&2
  exit 1
fi

echo "Ejecutando prueba EGLFS/iGPU (QML) desde $SRC_DIR..."
QT_QPA_PLATFORM=eglfs \
QT_QPA_EGLFS_INTEGRATION=eglfs_kms \
PYTHONPATH="$SRC_DIR" \
python3 "$SCRIPT" qml | tee "$LOG_FILE"

echo "Resultado guardado en $LOG_FILE"
