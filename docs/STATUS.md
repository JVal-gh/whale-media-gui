# Estado de continuidad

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