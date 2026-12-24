# Estado de continuidad

Actualiza esta tabla al iniciar, cerrar, bloquear o descartar una tarea. Cada agente registra solo su propio trabajo o una asignación confirmada.

| Tarea | Tipo | Agente | Estado | Nota |
|---|---|---|---|---|
| Crash menú flotante XFCE (`AsyncQuery` → `BackgroundQuery`) | bugfix | Gemini/Antigravity | done | Corregido `ImportError` en `xfce_shortcuts.py`, `raise_()` en `return_hint.py` y test en `tools/test-controller-handoff.py`. |
| Bloque 1: teclado unificado y menú/teclado flotante (Qt y Wayland/Cog) | development | Gemini/Antigravity | done | `ui/keyboard_backend.py`, `TextKeyboard`, `FloatingKeyboard`, `kiosk_bar.py` y opción **Teclado** (`keyboard/close_on_accept`, defecto `False`). |
| Bloque 2: mando Xbox en Cog (`evdev` + `UInput`) | development | Gemini/Antigravity | done | `input/wayland_controller.py`, `kiosk_bar.py`, `WHALE_CONTROLLER_POLICY`, `72-whale-uinput.rules` en `install.sh` y tests en `test-kiosk-overlay.py`. |
| Validar bloque 2 (mando Xbox en Cog con `uinput`) | testing | Gemini/Antigravity | planned | Desplegado en `~/whale-native/src` (respaldo `whale-kiosk-menu-backup-20261224-0945`), `uinput` activo. OK: 17/17 overlay, 39/39 handoff. Pendiente mando real en TV. |
| Validar menú flotante XFCE, teclado unificado y menú/teclado Cog | testing | Gemini/Antigravity | done | Validado en `media-srv` (39/39 + 13/13 + `test-ui-stability.py`) y VNC `:2` (`1920x1080`). Pendiente despliegue en `~/whale-native/src` y prueba en TV (`xfwm4`/`labwc`). |
| Validar en TV recuperación HDMI 2.0 (hotplug DRM) en EGLFS | testing | Gemini/Antigravity | planned | Desplegado (`whale-drm-hotplug-backup-20261223-0800/`). Pendiente apagar/encender TV tras recargar el supervisor. |
| Moonlight · Medir apertura y retorno en TV | testing | Gemini/Antigravity | planned | Cronometrar apertura hasta primer fotograma, cierre, retorno, foco por ID y primera pulsación; registrar en `TESTING.md`. |
| Validar en TV cursor oculto y desplegable de `⚙` (Reiniciar/Apagar) | testing | Gemini/Antigravity | planned | Comprobar cursor oculto y menú (`×`, `⇥`, `↻`, `⏻`) con teclado/mando y confirmación en `carousel` y `classic`. |
| Validar en TV WPE/Cog en `labwc` (4K60 y entrada) | testing | Gemini/Antigravity | planned | Validado en VNC `:2` (1080p y 4K). Pendiente prueba física en TV a 4K60. |
| 0.0.13 · Medir `x` de la cinta QML en EGLFS durante suspensión | testing | sin asignar | planned | Repetir medición directa de `x` (5 ciclos, foco y primera pulsación) con [bench-0013-qml-motion.py](../tools/bench-0013-qml-motion.py) en `eglfs`. Requiere autorización física en TV. |
| Validación física de 0.0.11.3 en TV y NUC | testing | Gemini/Antigravity | wip | Pendiente LightDM real (parcial en `vt7`, 23/12/2026), 0.0.12 4K60/entrada y `/home/user/run-eglfs-qml-check.sh`. |
| Silent Boot | system | Codex | wip | Revisados getty, PAM y Bash. Preparado [ensayo físico](NATIVE_LOGIN.md#ensayo-físico-de-silent-boot); pendiente autorización en TV/reinicio. |

## Estado actual

Rama `refactor/stability` en `v0.0.13.4`. Pendiente validación física en TV y NUC.
