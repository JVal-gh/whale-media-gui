# Estado de continuidad

## Seguimiento de tareas

Actualiza esta tabla al iniciar, cerrar, bloquear o descartar una tarea. Cada agente registra solo su propio trabajo o una asignación confirmada.

| Tarea | Agente | Estado | Nota |
|---|---|---|---|
| Validar en TV recuperación HDMI 2.0 (hotplug DRM) en EGLFS | Gemini/Antigravity | planned | `drm_hotplug.py`, `supervisor.py` y `__main__.py` ya implementados y desplegados (`/home/user/whale-drm-hotplug-backup-20261223-0800/`). Pendiente prueba física apagando y encendiendo la TV tras recargar el supervisor. |
| Moonlight · Medir apertura y retorno en TV | Gemini/Antigravity | planned | Con el supervisor y portales GTK/Desktop ya desplegados (sin retardo D-Bus en headless), cronometrar desde activar el tile hasta el primer fotograma visible de Moonlight. Cerrar Moonlight, comprobar el retorno a Whale, el foco por ID y la primera pulsación del mando. Registrar tiempo, resultado y posibles timeouts de Settings/FileChooser en TESTING.md. |
| Validar en TV cursor oculto y desplegable del engranaje (Reiniciar/Apagar) | Gemini/Antigravity | planned | Tras recargar Whale en EGLFS (`~/whale-native/src`), comprobar en la TV que no aparece el cursor del ratón en Whale (ni al mover el Rii) y que el desplegable de `⚙` muestra `×`, `⇥`, `↻` y `⏻` sin mover márgenes, con navegación teclado/mando y diálogo de confirmación en `carousel` y `classic`. |
| Validar en TV WPE/Cog en labwc (4K60 y entrada) | Gemini/Antigravity | planned | WPE/Cog + `labwc` + `kiosk_bar` ya desplegados y validados en VNC `:2` (1080p y 4K). Pendiente prueba física en TV a 4K60 y navegación/entrada real. |
| Revisar detección de mando Xbox en menú flotante de escritorio (`Ctrl+Alt+M`) | Sin asignar | planned | No detecta el mando conectado, no muestra el porcentaje de batería, no actualiza la leyenda del shortcut al mando de Xbox y no permite cerrar el menú con el botón B. |
| 0.0.13 · Medir `x` de la cinta QML en EGLFS durante la suspensión | Sin asignar | planned | Repetir la medición directa de `x` (5 ciclos, dos posiciones previas, muestreo suspendido, posición final, tile por ID y primera pulsación) con backend acelerado en EGLFS/iGPU, con [bench-0013-qml-motion.py](../tools/bench-0013-qml-motion.py) adaptado a `eglfs`. La prueba previa de Gemini solo contó `frameSwapped`. Requiere autorización específica (sesión física y TV). |
| Validación física de 0.0.11.3 en TV y NUC | Gemini/Antigravity | wip | Pendiente completar LightDM real (parcialmente validado en `vt7` el 23/12/2026), 0.0.12 4K60/entrada y `/home/user/run-eglfs-qml-check.sh`. |
| Silent Boot | Codex | wip | Revisados getty, PAM y Bash. Preparado el [ensayo físico de autologin y login manual](NATIVE_LOGIN.md#ensayo-físico-de-silent-boot). Pendiente de autorización para observar la TV, reiniciar y cerrar la sesión de prueba. |

## Estado actual

La rama activa (`refactor/stability`) está publicada en `v0.0.13.3` y desplegada en `~/whale-native/src` del NUC. El historial de cambios y las pruebas anteriores se consultan en [CHANGELOG.md](../CHANGELOG.md) y [TESTING.md](TESTING.md). Queda pendiente la validación física en la TV de los puntos `planned` y `wip` de la tabla.
