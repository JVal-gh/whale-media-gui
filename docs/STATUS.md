# Estado de continuidad

## Seguimiento de tareas

Actualiza esta tabla al iniciar, cerrar, bloquear o descartar una tarea. Cada agente registra solo su propio trabajo o una asignación confirmada.

| Tarea | Agente | Estado | Nota |
|---|---|---|---|
| Ocultar el cursor del ratón en Whale | Sin asignar | planned | Revisar por qué aparece el cursor del ratón en Whale; no debería mostrarse. |
| Escalar interfaz WebKit/Cog y barra de navegación de forma responsive | Sin asignar | planned | Hacer responsive los menús de WebKit y la barra de navegación propia (`kiosk_bar`) según la resolución (p. ej. 1080p vs 4K) para que sean legibles en cualquier pantalla. |
| Añadir Apagar y Reiniciar al menú del engranaje | Sin asignar | planned | Añadir las opciones de apagar y reiniciar junto a cerrar sesión en el desplegable del menú de engranaje. |
| Revisar detección de mando Xbox en menú flotante de escritorio (`Ctrl+Alt+M`) | Sin asignar | planned | No detecta el mando conectado, no muestra el porcentaje de batería, no actualiza la leyenda del shortcut al mando de Xbox y no permite cerrar el menú con el botón B. |
| 0.0.13 · Medir `x` de la cinta QML en EGLFS durante la suspensión | Sin asignar | planned | Repetir la medición directa de `x` (5 ciclos, dos posiciones previas, muestreo suspendido, posición final, tile por ID y primera pulsación) con backend acelerado en EGLFS/iGPU, con [bench-0013-qml-motion.py](../tools/bench-0013-qml-motion.py) adaptado a `eglfs`. La prueba previa de Gemini solo contó `frameSwapped`. Requiere autorización específica (sesión física y TV). |
| 0.0.11.3 · Moonlight en labwc y Silent Handoff en tty3 | Gemini/Antigravity | done | Validado en TV tras reinicio del NUC (despliegue respaldado en `/home/user/whale-00113-backup-20261222`): **XFCE** abre y vuelve limpio **sin comandos ni cursor** en `tty3` y sin procesos residuales; **Moonlight sobre `labwc`** abre con VA-API HEVC 10-bit y vuelve limpio a Whale (pendiente quitar retardo ~25 s por timeout D-Bus `org.freedesktop.portal.FileChooser` en Flatpak). Pruebas previas: `test-controller-handoff.py` 27/27, `test-tile-catalog.py` 13/13, `test-wpe-audit.py` 10/10, `test-native-login.sh` OK. |
| 0.0.12 · Depurar pantalla negra de WPE/Cog en labwc y retardo D-Bus de Moonlight | Gemini/Antigravity | wip | **Punto 1 validado en TV:** `services/kiosk.py` desplegado en `~/whale-native/src/media_center/services/kiosk.py` (respaldo `/home/user/whale-kiosk-fix-backup-20261222-194407`) aislando `DBUS_SESSION_BUS_ADDRESS`, `GTK_USE_PORTAL=0`, `labwc -S` y `trap cleanup` en `session.sh`; `test-controller-handoff.py` 28/28 OK y **Jellyfin abre correctamente en la TV**. Pendiente solo el punto 2 (retardo ~25 s por timeout D-Bus `org.freedesktop.portal.FileChooser` en Moonlight Flatpak). |
| Silent Handoff · Fotograma negro al cerrar | Codex | done | En VNC :2, captura classic de 1920×1080 con 21 404 píxeles residuales de intensidad máxima 1/255. La cortina cubría toda la ventana. Sincronizar Qt y mantener 50 ms el último fotograma opaco permitió pasar la aserción original en classic. |
| Silent Handoff · Regresión del último fotograma tras la corrección | Gemini/Antigravity | done | Incorporado `transitions.py` actualizado a `/tmp/whale-src-0013` en VNC `:2`. Ejecutado `test-ui-stability.py` 5 veces por modo: **15/15 PASS** (`classic` 5/5, `widget` 5/5, `quick` 5/5) con negro exacto antes del cierre. Documentado en [TESTING.md](TESTING.md#comparación-del-fotograma-de-cierre-en-vnc). |
| 0.0.13 · Repetir el traspaso a negro tras reiniciar VNC :2 | Gemini/Antigravity | done | Ejecutados los 6 casos (`con_fix` y `sin_fix` × `classic`, `widget`, `quick`) y documentados en [TESTING.md](TESTING.md#comparación-del-fotograma-de-cierre-en-vnc). Todos pasaron `check_window` y fallaron `check_handoff` (`Handoff closed before the window was fully black`), demostrando que el fallo es ajeno al fix de suspensión QML de Claude. |
| Reiniciar la sesión VNC :2 del NUC | Codex | done | TigerVNC y XFCE reiniciados a 1920 × 1080. Puerto 5902 en escucha. Cage/Cog quedó fuera del reinicio. |
| 0.0.13 · Regresión y selección suspendida tras fix QML | Gemini/Antigravity | done | Verificado sobre `/tmp/whale-src-0013` con los cambios de Claude (`main_window.py` + `quick_carousel.qml`): `test-tile-catalog.py` OK (13/13 en 0,013 s). En `test-ui-stability.py` (`classic`, `widget`, `quick`, VNC `:2`), todo `check_window` pasó y `check_handoff` falló `assert image == black` (ventana no completamente negra al cerrar en `xcb`). En [test-suspended-selection.py](../tools/test-suspended-selection.py), la selección cambió durante la suspensión (`0 → 1 → 1 → 2`) y `suspended_flag` volvió a `false`. Intento de `eglfs_kms` por SSH falló con `no screens available` (requiere ejecución directa en VT/tty3 físico con DRM master). |
| 0.0.13 · Medir el movimiento de la cinta durante la suspensión QML | Claude | done | Hecho: medición directa de `x` en VNC `:2` (quick, software, 5 ciclos) y corrección mínima en `quick_carousel.qml` y `main_window.py` (`x` congelada, posición final, tile por ID y primera pulsación correctos). Detalle en [TESTING.md](TESTING.md#movimiento-de-la-cinta-qml-durante-la-suspensión-quick). Cerrado: `test-tile-catalog.py` (13/13), regresión de los tres modos (`test-ui-stability.py` 15/15 tras el fix de `transitions.py` por Codex) y verificación en `eglfs`/`eglfs_kms` físico (5 ciclos OK) ya están completados y documentados por Codex y Gemini/Antigravity. |
| 0.0.13 · Crear «Acerca de» en la primera visita | Codex | done | La página se crea al activar su opción, aplica la escala vigente y se reutiliza al volver. |
| 0.0.13 · Validar «Acerca de» bajo demanda | Gemini/Antigravity | done | Validado en VNC `:2` con [bench-0013-about.py](../tools/bench-0013-about.py) y documentado en [TESTING.md](TESTING.md#validación-de-acerca-de-bajo-demanda). Primera apertura de Opciones: `classic` 211,38→170,39 ms, `widget` 199,52→171,81 ms, `quick` 228,12→156,24 ms. Primera visita a «Acerca de» vía `activate_option(6)` ~53,7–55,8 ms, reapertura ~14–16 ms; reutilización, geometría, cierre y retorno de foco (`Escape`) OK. |
| 0.0.13 · Medir el coste por subpágina de Opciones | Gemini/Antigravity | done | Desglosado en VNC `:2` con [bench-0013-details.py](../tools/bench-0013-details.py) y documentado en [TESTING.md](TESTING.md#desglose-por-subpágina-de-opciones-themeoptionsdialog). `about_page` cuesta ~40 ms (única candidata clara a carga bajo demanda); el sobrecoste final de estilo/layout tras añadir páginas es ~86–89 ms. |
| 0.0.13 · Verificar la suspensión QML | Gemini/Antigravity | done | Verificados 5 ciclos de suspensión/reanudación en `quick` sobre VNC `:2` (`QT_QUICK_BACKEND=software`) con [bench-0013-details.py](../tools/bench-0013-details.py) y documentados en [TESTING.md](TESTING.md#suspensión-qml-en-5-ciclos-quick). Selección intacta (`0→1→0→1→0→1`); `frameSwapped` en 0. **También ejecutado en `eglfs`/`eglfs_kms` físico (iGPU)** mediante `run-eglfs-qml-check.sh` desde `tty2` (`/tmp/eglfs-qml-check.log`, `quick_backend: ""`): 5 ciclos correctos (`0→1→0→1→0→1`), `baselineOffset: 0.0`, `frameSwapped: 0` en las tres fases (`before`/`during`/`after`). |
| 0.0.13 · Ejecutar las pruebas de rendimiento | Gemini/Antigravity | done | Línea base medida en VNC `:2` (`1920x1080`, `xcb`, `QT_QUICK_BACKEND=software`) con [bench-0013.py](../tools/bench-0013.py) y documentada en [TESTING.md](TESTING.md#resultados-0013-línea-base-en-vnc-2). Primera apertura de Opciones ~200–228 ms (+11,4 MiB PSS), estable tras 5 ciclos; CPU en reposo 0,11 %; en movimiento `widget` 62,48 % vs `quick` 39,59 % vs `classic` 28,01 %. |
| 0.0.13 · Preparar el bloque de rendimiento de la interfaz | Codex | done | Revisado el ciclo de vida y documentado el [protocolo para los cinco bloques](TESTING.md#protocolo-para-0013). Pendiente tomar la línea base en VNC antes de elegir cambios. |
| Migrar el entorno Whale a `E:\Project\Whale_agentic` | Codex | done | Repositorios, pruebas y archivos copiados y comprobados. |
| Validación física de 0.0.11.3 en TV y NUC | Gemini/Antigravity | wip | Iniciada tras reinicio del NUC (`tty3` activo, `/run/lock/whale-eglfs.lock` OK, Rii `event4`–`event7` OK, mando Xbox no detectado aún). Detectados y parcheados en local dos bloqueos físicos: Moonlight pedía X11 porque `cage` ya no está instalado (migrado a `labwc`) y al abrir XFCE se veían comandos en `tty3` (Silent Handoff silenciado a `supervisor.log` + limpieza `tty3`). Pendiente pasar pruebas, desplegar y reanudar validación física (incluido LightDM real, 0.0.12 4K60/entrada y `/home/user/run-eglfs-qml-check.sh` al final). |
| Silent Boot | Codex | wip | Revisados getty, PAM y Bash. Preparado el [ensayo físico de autologin y login manual](NATIVE_LOGIN.md#ensayo-físico-de-silent-boot). Pendiente de autorización para observar la TV, reiniciar y cerrar la sesión de prueba. |
| Reparar rutas de worktrees Git en E:\Project\Whale_agentic\repos | Gemini/Antigravity | done | Los 5 worktrees apuntan ahora a repos/whale-media-gui y pasan git worktree list y git status -sb. |
| 0.0.12 · Integración y auditoría WPE/Cog | Gemini/Antigravity | wip | Sustituido Cage por `labwc` 0.8.3 + barra superior minimalista Wayland estilo Whale (`media_center.ui.kiosk_bar` con GTK3/GtkLayerShell y botón `✕ Volver a Whale`), con `cog` maximizado debajo, cookies SQLite persistentes y handoff `--web-kiosk`. Verificadas 49 pruebas automatizadas + `test-native-login.sh` + smoke test `labwc + kiosk_bar + cog` en el NUC. Desplegado en `~/whale-native` con respaldo en `/home/user/whale-labwc-backup-20261222-183907`. Pendiente prueba visual del usuario en VNC `:2` y validación física en TV 4K60/entrada. |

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
