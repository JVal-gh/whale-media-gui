# Estado de continuidad

Actualiza esta tabla al iniciar, cerrar, bloquear o descartar una tarea. Cada agente registra solo su propio trabajo o una asignación confirmada.

| Tarea | Tipo | Agente | Estado | Nota |
|---|---|---|---|---|
| Validar bloque 2 (mando Xbox en Cog con `uinput`) | testing | Gemini/Antigravity | planned | Desplegado en `~/whale-native/src` (respaldo `whale-kiosk-menu-backup-20261224-0945`), `uinput` activo. OK: 17/17 overlay, 39/39 handoff. Pendiente mando real en TV (`labwc`/`cog` y `xfwm4`). |
| Validar en TV recuperación HDMI 2.0 (hotplug DRM) en EGLFS | testing | Gemini/Antigravity | planned | Desplegado (`whale-drm-hotplug-backup-20261223-0800/`). Pendiente apagar/encender TV tras recargar el supervisor. |
| Moonlight · Medir apertura y retorno en TV | testing | Gemini/Antigravity | planned | Cronometrar apertura hasta primer fotograma, cierre, retorno, foco por ID y primera pulsación; registrar en `TESTING.md`. |
| Validar en TV cursor oculto y desplegable de `⚙` (Reiniciar/Apagar) | testing | Gemini/Antigravity | planned | Comprobar cursor oculto y menú (`×`, `⇥`, `↻`, `⏻`) con teclado/mando y confirmación en `carousel` y `classic`. |
| Validar en TV WPE/Cog en `labwc` (4K60 y entrada) | testing | Gemini/Antigravity | planned | Validado en VNC `:2` (1080p y 4K). Pendiente prueba física en TV a 4K60. |
| 0.0.13 · Medir `x` de la cinta QML en EGLFS durante suspensión | testing | sin asignar | planned | Repetir medición directa de `x` (5 ciclos, foco y primera pulsación) con [bench-0013-qml-motion.py](../tools/bench-0013-qml-motion.py) en `eglfs`. Requiere autorización física en TV. |
| Validación física de 0.0.11.3 en TV y NUC | testing | Gemini/Antigravity | wip | Pendiente LightDM real (parcial en `vt7`, 23/12/2026), 0.0.12 4K60/entrada y `/home/user/run-eglfs-qml-check.sh`. |
| Silent Boot | system | Codex | wip | Revisados getty, PAM y Bash. Preparado [ensayo físico](NATIVE_LOGIN.md#ensayo-físico-de-silent-boot); pendiente autorización en TV/reinicio. |
| 0.0.14 M1 · Despiece de `main_window.py` y encapsulado X11/XTest | refactor | sin asignar | planned | Extraer catálogo/persistencia a `services/tile_catalog.py`, mover diálogos embebidos a `ui/dialogs/` y encapsular `libX11`/`libXtst`/`xprop` tras una capa común manteniendo `test-tile-catalog.py` y `test-controller-handoff.py` en verde. |
| 0.0.14 M2 · Contrato `WhaleController` + `TileListModel` y vistas QML (`Quick` y `Classic`) | feature | sin asignar | planned | Definir contrato único PySide6→QML, implementar `CarouselView.qml` y `ClassicGridView.qml` y retirar vistas QWidget duplicadas (`CarouselScrollArea`, `CarouselTile`, `MediaCard`, `ThemeTile`), con `QT_QUICK_BACKEND=software` como respaldo. |
| 0.0.14 M3 · Capa de sistema separada y escalado responsive (`720p`–`2160p`) | feature | sin asignar | planned | Introducir `ThemeMetrics.qml` + `responsive.py` ampliado y desacoplar la capa de sistema (cortina Silent Handoff, cabecera/energía, avisos y teclado sobre `KeyboardBackend`) de la vista principal. |
| 0.0.14 M5 · Regresión QML único, VNC multi-resolución y docs | testing | sin asignar | planned | Adaptar `tools/test-ui-stability.py` a `quick`/`classic` QML + backend software, validar en VNC `:2` (`720p`, `1080p`, `1440p`, `2160p`) y actualizar `ARCHITECTURE.md`, `DEPENDENCIAS-Y-FLUJOS.md` y `TESTING.md`. |
| 0.0.14.1 M4 · Salto a `QQuickWindow` puro y overlays QML | refactor | sin asignar | planned | Fase posterior tras validar `0.0.14` y las mediciones de `0.0.13` en TV: portar fondo/partículas (`QQuickPaintedItem`), cortina y diálogos del sistema a overlays QML sobre `QQuickWindow` puro. |

## Estado actual

Rama `refactor/stability` en `v0.0.13.4`. Pendiente validación física en TV y NUC.
