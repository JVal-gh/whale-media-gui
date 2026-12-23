# Estado de continuidad

## Seguimiento de tareas

Actualiza esta tabla al iniciar, cerrar, bloquear o descartar una tarea. Cada agente registra solo su propio trabajo o una asignación confirmada.

| Tarea | Agente | Estado | Nota |
|---|---|---|---|
| Mejoras QoS en supervisor (límite de reinicios, rotación de log, entorno y tty3) | Gemini/Antigravity | done | Aplicados en `src/media_center/supervisor.py`, `docs/SUPERVISOR.md` y `tools/test-controller-handoff.py`: importación compartida de `DRM_HOTPLUG_RESTART_STATUS`, guardia contra bucles de reinicio internos (`RESTART_LOOP_LIMIT = 5` en `RESTART_LOOP_WINDOW = 30.0` s), limpieza de `RETURN_ERROR_ENV`/`RETURN_TILE_ENV` en reinicios internos, rotación automática de `supervisor.log` (`rotate_native_output_log()`) entre reinicios y handoffs, `KEYBOARD_MODE_TIMEOUT = 5` sin enmascarar excepciones en `native_keyboard_mode()`, monitorización DRM tras cierre temprano de `ready_fd`, log `INFO` para salida `45` y limpieza centralizada `_WHALE_INTERNAL_ENV` en `moonlight_labwc_launch()`. Eliminado párrafo duplicado en `docs/SUPERVISOR.md`. Además, cierre explícito del socket netlink si falla `setblocking`/`bind` en `drm_hotplug.py` y actualización del docstring `Cage` → `labwc` en `session_processes.py`. Validado en NUC en directorio temporal aislado (`py_compile` + `tools/test-controller-handoff.py -v`: **38/38 OK** en 1,267 s). Desplegado en `~/whale-native/src` (respaldo en `/home/user/whale-supervisor-qos-backup-20261223/`) y publicado como `v0.0.13.3`. |
| Menú flotante y teclado en pantalla en WebKit/Cog con ajuste en Opciones | Gemini/Antigravity | done | Implementado en `kiosk_bar.py` (`GtkLayerShell` `Layer.OVERLAY` + `KeyboardMode.NONE`, `SIGUSR1`, `--no-menu`, teclado QWERTY/símbolos/tildes con `wtype`), cableado `kiosk/overlay_controls` en `ThemeOptionsDialog.interface_page`, `i18n.py`, `supervisor.py` y `services/kiosk.py`. Validados en NUC `tools/test-kiosk-overlay.py` (9/9), generación ON/OFF de `rc.xml`/`session.sh`, prueba headless `labwc` + `SIGUSR1` + `wtype` y validación visual en VNC `:2` (barra, menú flotante, OSK, foco conservado en `cog` y entrada con `wtype`, además de fix de contraste en hover CSS `transition: none`). Desplegado en `~/whale-native/src` (respaldo en `/home/user/whale-kiosk-overlay-backup-20261223/`). Pendiente prueba física en TV tras recargar Whale. |
| Botón de suspensión de pantalla junto a logout y ajuste de apagado automático | Gemini/Antigravity | done | Implementados `services/display_sleep.py`, botón `☽` junto a `⇥` en `_header_buttons()` (`carousel` y `classic`), subpágina `Pantalla` en `ThemeOptionsDialog` (`Sin apagado`, `5 min`, `15 min`, `30 min`, `1 h`, `2 h` en `screen/sleep_minutes` + casilla `Recuperación DRM (HDMI 2.0) al despertar` en `screen/drm_wake_reset`, activada por defecto usando `DRM_HOTPLUG_RESTART_STATUS = 45` hacia `supervisor.py` en EGLFS), traducciones en `i18n.py`, test `tools/test-display-sleep.py` y actualización de `DEPENDENCIAS-Y-FLUJOS.md`. Validado en NUC (`tools/test-display-sleep.py`: 4/4 OK) y desplegado junto con `main_window.py` en `~/whale-native/src` (respaldo en `/home/user/whale-kiosk-overlay-backup-20261223/`). Pendiente validación visual en TV tras recargar Whale. |
| Validar en TV recuperación HDMI 2.0 (hotplug DRM) en EGLFS | Gemini/Antigravity | planned | `drm_hotplug.py`, `supervisor.py` y `__main__.py` ya implementados y desplegados (`/home/user/whale-drm-hotplug-backup-20261223-0800/`). Pendiente prueba física apagando y encendiendo la TV tras recargar el supervisor. |
| Moonlight · Medir apertura y retorno en TV | Gemini/Antigravity | planned | Con el supervisor y portales GTK/Desktop ya desplegados (sin retardo D-Bus en headless), cronometrar desde activar el tile hasta el primer fotograma visible de Moonlight. Cerrar Moonlight, comprobar el retorno a Whale, el foco por ID y la primera pulsación del mando. Registrar tiempo, resultado y posibles timeouts de Settings/FileChooser en TESTING.md. |
| Validar en TV cursor oculto y desplegable del engranaje (Reiniciar/Apagar) | Gemini/Antigravity | planned | Tras recargar Whale en EGLFS (`~/whale-native/src`), comprobar en la TV que no aparece el cursor del ratón en Whale (ni al mover el Rii) y que el desplegable de `⚙` muestra `×`, `⇥`, `↻` y `⏻` sin mover márgenes, con navegación teclado/mando y diálogo de confirmación en `carousel` y `classic`. |
| Validar en TV WPE/Cog en labwc (4K60 y entrada) | Gemini/Antigravity | planned | WPE/Cog + `labwc` + `kiosk_bar` ya desplegados y validados en VNC `:2` (1080p y 4K). Pendiente prueba física en TV a 4K60 y navegación/entrada real. |
| Revisar detección de mando Xbox en menú flotante de escritorio (`Ctrl+Alt+M`) | Sin asignar | planned | No detecta el mando conectado, no muestra el porcentaje de batería, no actualiza la leyenda del shortcut al mando de Xbox y no permite cerrar el menú con el botón B. |
| 0.0.13 · Medir `x` de la cinta QML en EGLFS durante la suspensión | Sin asignar | planned | Repetir la medición directa de `x` (5 ciclos, dos posiciones previas, muestreo suspendido, posición final, tile por ID y primera pulsación) con backend acelerado en EGLFS/iGPU, con [bench-0013-qml-motion.py](../tools/bench-0013-qml-motion.py) adaptado a `eglfs`. La prueba previa de Gemini solo contó `frameSwapped`. Requiere autorización específica (sesión física y TV). |
| Validación física de 0.0.11.3 en TV y NUC | Gemini/Antigravity | wip | Pendiente completar LightDM real (parcialmente validado en `vt7` el 23/12/2026), 0.0.12 4K60/entrada y `/home/user/run-eglfs-qml-check.sh`. |
| Silent Boot | Codex | wip | Revisados getty, PAM y Bash. Preparado el [ensayo físico de autologin y login manual](NATIVE_LOGIN.md#ensayo-físico-de-silent-boot). Pendiente de autorización para observar la TV, reiniciar y cerrar la sesión de prueba. |

## Verificado en Git local

- El trabajo de P0 REV2 parte del prelanzamiento 0.0.11.2 (`2b49171`) y del contexto de auditoría registrado en `1edd5b7`.
- `8f0019e` integra consultas asíncronas, recuperación de aplicaciones, creación del menú activo y optimización de partículas. Los commits posteriores ya integran aislamiento del supervisor y políticas de captura del mando. Consulta el [changelog](../CHANGELOG.md) antes de reabrir esos bloques.

## Prelanzamiento 0.0.11.3

- El [prelanzamiento](https://github.com/JVal-gh/whale-media-gui/releases/tag/v0.0.11.3) reúne la integridad del catálogo, el orden y foco por ID, la detección de conflictos y Silent Handoff. Las [notas bilingües](../CHANGELOG.md#v00113) separan las pruebas aisladas de las pendientes en la TV.
- El despliegue en el NUC usa `~/whale-native/src` y reserva `/home/user/whale-0.0.11.3.xaBSrHTB/` para el código anterior, el lanzador y una copia de los archivos de tiles existentes. La sesión EGLFS ya abierta conserva el proceso cargado hasta el siguiente inicio de sesión.
- Queda pendiente la validación física de EGLFS, DRM, tty3, LightDM y el mando. Silent Boot y los paneles bajo demanda quedan aplazados.

## NUC y pendientes

- El usuario confirmó el despliegue de `8f0019e` en `~/whale-native/src` y su respaldo en `~/whale-deploy.ZlVB0u7F/previous-src`. La revisión ejecutada hoy en el NUC queda por comprobar.
- Durante la auditoría se cerró la instancia X11 antigua y se conservó su autostart como `~/.config/autostart/media-center.desktop.before-whale-native`. XFCE siguió activo. Comprueba el estado efectivo antes de restaurar ese archivo o lanzar otra instancia.
- Sigue aplazada la validación física de los cambios recientes con EGLFS, DRM y mando Xbox. Las pruebas X11 y simuladas están en [TESTING](TESTING.md).

## P0 REV2 · Validación de tiles

- El cargador valida el esquema, los campos y los IDs. Conserva la primera entrada válida de cada ID y omite las entradas no recuperables. Si hay entradas inválidas, la migración se aplica solo en memoria. Si el catálogo es ilegible o su esquema no es compatible, se muestran los valores predeterminados y se conserva el archivo.
- En el NUC pasaron `PYTHONPATH=src python3 tools/test-tile-catalog.py` con cinco casos en archivos temporales y las regresiones `classic`, `widget` y `quick` en VNC `:2`. Se usó un perfil aislado. La TV y el despliegue físico quedan fuera de esta prueba.
- Guardar explícitamente desde el editor sustituye el catálogo por los tiles visibles tras una recuperación parcial, siempre que la versión del disco siga vigente.

## P0 REV2 · Orden de tiles por ID

- El orden del carrusel se guarda en `carousel-order.json` versión 2 con IDs y escritura atómica. Los archivos antiguos se leen por nombre y se convierten al guardar. Los nombres repetidos se resuelven por orden de catálogo, los IDs borrados se omiten y las altas se añaden al final. Los tiles integrados conservan sus IDs aunque cambie el orden de los valores predeterminados.
- Pasaron nueve pruebas del catálogo y del orden con archivos temporales, y las regresiones `classic`, `widget` y `quick` en VNC `:2` aislado.

## P0 REV2 · Conflictos al guardar tiles

- El editor carga el catálogo y el orden del disco al abrirse. Si cualquiera cambia antes de guardar, bloquea el guardado y permite conservar el borrador o descartarlo y recargar. El carrusel comprueba la versión del orden antes de cada movimiento y revierte el movimiento si falla el guardado.
- El editor, el carrusel y la migración automática comparten un bloqueo. Si falla la escritura del orden después de guardar el catálogo, se intenta restaurar el catálogo anterior.
- En el NUC pasaron las 12 pruebas automatizadas y el flujo de conflicto en VNC `:2` con dos procesos y un perfil aislado. El carrusel guardó un nuevo orden, el editor conservó el borrador y luego recargó el orden del disco. Se verificó la navegación con un evento de teclado Qt y las acciones de mando simuladas. El mando físico sigue pendiente.

## P0 REV2 · Supervisor y consola en aislamiento

- En el NUC pasaron las 24 pruebas de supervisor y mando y el ensayo de instalación y reversión de consola con un sistema de archivos temporal y servicios simulados.
- Con el plazo de producción de 30 s, un hijo simulado dejó de enviar latidos tras anunciar que estaba listo. El supervisor lo terminó y recogió, y una ventana Qt de recuperación abrió en X11 VNC `:2`. El ensayo completo tardó 30,2 s y quedó confirmado el retiro del proceso bloqueado.
- En VNC `:2` con perfil aislado pasaron los tres reinicios iniciados desde la interfaz por idioma, acento y tiles. El supervisor abrió cuatro procesos sucesivos, cada uno mostró su ventana y leyó los cambios guardados. Se comprobó que los tres procesos anteriores habían terminado.
- En el NUC pasaron 13 casos con llamadas simuladas a LightDM. Si el servicio ya está activo, el supervisor conserva la sesión. Si el inicio está habilitado y falla EGLFS sin recuperación X11, solicita un solo arranque y comprueba el estado. Se verificaron también inicio denegado, tiempo de espera agotado y servicio todavía inactivo.
- Queda pendiente el arranque real en tty3, la recuperación con el servicio LightDM real y las pruebas físicas con DRM y mando Xbox.

## P0 REV2 · Selección por ID y comandos de tiles

- En VNC `:2` con perfil aislado se comprobó la restauración por ID al volver de una sesión, con nombres duplicados, orden distinto y un ID eliminado. Clásico y carrusel conservaron la selección esperada.
- Tres acciones inválidas mostraron un aviso y mantuvieron el foco sin lanzar procesos externos. Se probó un comando con comillas sin cerrar, un binario inexistente y un kiosco sin URL.
- El editor valida la sintaxis de los tiles de comando normales al aceptar el borrador. Ante un error, conserva el borrador y devuelve el foco al comando. En el NUC pasaron las 12 pruebas del catálogo y la prueba VNC `:2` de rechazo, corrección y guardado. En VNC `:2` se verificó que el foco por ID se conserva tras reiniciar por idioma, acento y catálogo, incluso si cambia el orden. Si se elimina el tile seleccionado, se usa la selección predeterminada. Pasó en classic, widget y quick, junto con las 24 pruebas del supervisor y mando. El kiosco Firefox queda fuera de este trabajo y se marcará como obsoleto cuando se valide su sustitución por WPE/Cog.

## P0 REV2 · Silent Handoff en VNC

- La salida supervisada usa una cortina negra de 180 ms antes de cerrar Whale. Cubre el traspaso de sesión, el regreso desde X11-Fallback y el reinicio por ajustes. El último repintado se solicita mientras la ventana sigue visible. Si la ventana está oculta o no expuesta, el cierre continúa directamente.
- Pasaron 24 pruebas de supervisor y mando, 12 de catálogo y las regresiones `classic`, `widget` y `quick` en VNC `:2`. Se capturó una ventana negra justo antes de cerrar en los tres modos y se conservaron los códigos de salida.
- En una prueba con Qt Quick y destino XFCE simulado, transcurrieron 204 ms desde la solicitud hasta la llamada de cierre, sin contar la captura. El supervisor inició la acción después de recoger al primer proceso y la nueva ventana restauró el tile por ID.
- Falta comprobar en la TV el último fotograma en EGLFS, DRM/KMS, fbcon, cursor de la TTY y los traspasos reales con Cage y Xorg.

## Próximo módulo

La auditoría 0.0.11.2 REV2 del 22/12/2026 actualiza la prioridad a P0. Silent Handoff entra en 0.0.11.3. El fundido de salida y la secuencia de cierre ya se probaron en VNC. Queda validar DRM y la TTY física cuando haya autorización. Silent Boot queda definido para una versión posterior. La validación física sigue aplazada. Revisar el módulo elegido antes de proponer cambios y esperar autorización para implementar. Los paneles bajo demanda (P1) se aplazan hasta tener una medición que justifique el cambio. Véase [ROADMAP](ROADMAP.md).
