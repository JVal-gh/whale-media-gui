# Auditoría independiente WPE/Cog (0.0.12)

> **Nota histórica/de auditoría:** El módulo `wpe_audit/` se mantiene como banco de pruebas independiente. En producción (desde `v0.0.13`), las sesiones `--web-kiosk` y Moonlight usan **`labwc` + `cog` + `kiosk_bar`** (no `cage`).

Este módulo evalúa **WPE WebKit + Cog** (con y sin **Cage**) frente al kiosco actual de **Firefox** sin modificar el flujo de producción de Whale ni el perfil `~/.local/share/media-center-ui/firefox-kiosk`.

El kiosco Firefox se conserva intacto durante toda la evaluación y solo se marcará como obsoleto cuando se validen todos los ejes de esta auditoría.

## Dependencias en Debian 13 (trixie)

El módulo de sondeo (`probe`) es de solo lectura y no instala paquetes. Para ejecutar las pruebas reales con Cog y Cage en el NUC:

```bash
sudo apt install cog cage gstreamer1.0-tools gstreamer1.0-vaapi
```

> En Debian 13 `gstreamer1.0-plugins-bad` ya incluye los decodificadores modernos `va` (`vah264dec`, `vah265dec`, `vavp9dec`, `vaav1dec`). `gstreamer1.0-vaapi` es opcional como respaldo clásico.

## Comandos disponibles

Desde la raíz del repositorio:

### 1. Sondeo de entorno (Cage, Cog, VA-API, GStreamer, DRM 4K y entrada)

```bash
PYTHONPATH=src python3 -m media_center.wpe_audit probe
# o en JSON:
PYTHONPATH=src python3 tools/wpe-audit.py probe --json
```

### 2. Listar tiles URL de Whale (solo lectura)

```bash
PYTHONPATH=src python3 tools/wpe-audit.py tiles
```

### 3. Previsualizar comando y perfil aislado (`--dry-run`)

```bash
PYTHONPATH=src python3 tools/wpe-audit.py run cog --url http://localhost:8096 --dry-run
PYTHONPATH=src python3 tools/wpe-audit.py run firefox --url http://localhost:8096 --dry-run
```

### 4. Comparativa automatizada frente a Firefox (harness local o tile URL)

El servidor local integrado (`--harness`) sirve una página HTML5 que mide `requestAnimationFrame` (FPS y p95), renderer WebGL, `MediaCapabilities.decodingInfo()` para H.264/HEVC/VP9/AV1 a 4K60, persistencia de cookies/`localStorage` y eventos de teclado/ratón/mando, mientras Python muestrea RSS, PSS, CPU %, tiempo de primera telemetría, limpieza de retorno y procesos residuales.

```bash
# Prueba anidada (por ejemplo en VNC :2 o sesión Wayland existente):
PYTHONPATH=src python3 tools/wpe-audit.py compare --harness --nested --duration 20 --save

# Prueba con un tile URL real de Whale:
PYTHONPATH=src python3 tools/wpe-audit.py compare --tile-id jellyfin --nested --duration 20 --save

# En consola local física (TTY con DRM, previa autorización):
PYTHONPATH=src python3 tools/wpe-audit.py compare --harness --firefox-cage --duration 20 --save
```

Los informes JSON y Markdown se guardan en `~/.local/share/media-center-ui/wpe-audit/reports/`.

### 5. Verificación de persistencia de cookies y almacenamiento

Ejecuta dos arranques consecutivos contra el mismo perfil aislado y comprueba que la cookie y `localStorage` sobreviven al reinicio:

```bash
PYTHONPATH=src python3 tools/wpe-audit.py cookies cog --nested --save
PYTHONPATH=src python3 tools/wpe-audit.py cookies firefox --nested --save
```

### 6. Pruebas interactivas (entrada y 4K60 manual)

```bash
PYTHONPATH=src python3 tools/wpe-audit.py run cog --harness --interactive --nested
```

## Criterios de evaluación antes de sustituir Firefox

1. **Cage y retorno:** salida limpia sin procesos residuales (`WPEWebProcess`, `WPENetworkProcess`, `cage`) y retorno estable a Whale en EGLFS.
2. **Tiles URL:** compatibilidad con URLs HTTP/HTTPS locales (Jellyfin, paneles) y servicios web externos.
3. **VA-API y codecs:** decodificación por hardware confirmada en Intel iHD (`vainfo` + `gst-inspect-1.0` + `MediaCapabilities`).
4. **4K60:** salida `3840x2160` estable a 60 FPS sin caída de frames ni degradación a software (`llvmpipe`).
5. **Entrada:** funcionamiento de teclado, ratón/Rii y mando (o atajo de salida limpio).
6. **Cookies:** persistencia de sesión entre cierres y reaperturas mediante `--cookie-jar=sqlite:...` junto a `XDG_DATA_HOME` aislado (`localStorage`/IndexedDB).
7. **Consumo:** comparación registrada de RSS, PSS, CPU % y tiempo de arranque frente a Firefox ESR.

## Pruebas unitarias

```bash
PYTHONPATH=src python3 tools/test-wpe-audit.py
```
