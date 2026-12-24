# Hoja de ruta

Actualizado a `v0.0.13.4` (rama `refactor/stability`). Los números futuros son orientativos. Consulta [STATUS](STATUS.md) antes de elegir un bloque.

## P0 · Validación física en TV y NUC (`0.0.11.3` – `0.0.13.4`)

El código de los bloques `0.0.11.3` a `0.0.13.4` está implementado y validado en pruebas aisladas y VNC (`39/39` handoff, `17/17` overlay, `15/15` UI stability, `13/13` catálogo). El objetivo inmediato es cerrar las pruebas pendientes en hardware real antes de iniciar la refactorización `0.0.14`:

1. **Supervisor, recuperación y mando (`0.0.11.3`).** Ya verificados en hardware el arranque real en `tty3`/autologin (`whale-login.sh` → `supervisor` → `eglfs`), la recuperación parcial a LightDM (`Xorg :0` en `vt7`) y 5 ciclos físicos en `eglfs`/`eglfs_kms`. Quedan en TV/NUC: completar la recuperación real con LightDM, ejecutar 20 ciclos con Moonlight y 20 con XFCE, validar reconexión Bluetooth y botones mantenidos, concurrencia VNC/EGLFS y medir el escaneo con un mando Xbox accesible.
2. **Silent Handoff y tiempos de Moonlight.** Fundido negro y sincronización de último fotograma validados (`15/15`) y traspaso limpio con XFCE en `tty3`. Falta cronometrar en TV apertura hasta primer fotograma, cierre, retorno, foco por ID y primera pulsación con Moonlight (registrar en `TESTING.md`), completar el resto de destinos y validar la recuperación tras una terminación abrupta.
3. **WPE/Cog en `labwc` (`0.0.12` + `0.0.13.4`).** Migrado de Cage a `labwc` + `kiosk_bar` + `cog` con cookies SQLite persistentes y escalado responsive (1080p–4K en VNC `:2`). Firefox sale del proyecto y no se realizarán pruebas ni comparativas sobre él. Falta validación física en TV a 4K60, VA-API/codecs, consumo propio y control con mando Xbox real vía `uinput` (`labwc`/`cog` y `xfwm4`).
4. **Rendimiento y hardware de TV (`0.0.13` – `0.0.13.3`).** Implementados «Acerca de» bajo demanda, suspensión de cinta QML, cursor oculto, Reiniciar/Apagar en `⚙`, suspensión de pantalla (`☽`), recuperación hotplug HDMI 2.0 (`drm_hotplug.py`), portales D-Bus en `labwc` y endurecimiento del supervisor (`v0.0.13.3`). Falta verificar en TV: recuperación hotplug HDMI 2.0 tras apagar/encender el televisor, cursor oculto y desplegable `⚙`, y medición directa de `x` de la cinta QML en `eglfs` (`bench-0013-qml-motion.py` / `run-eglfs-qml-check.sh`).

**Aceptación en TV.** Durante el traspaso normal no deben verse el prompt ni los diagnósticos. Medir el tiempo de transición y comprobar que el mando vuelve a responder y que finalizan los procesos de la sesión anterior. Registrar parpadeos de DRM/KMS, `fbcon` y límites de HDMI o firmware. Mantener el supervisor y la arquitectura existentes.

## Etapas posteriores

| Objetivo | Alcance |
|---|---|
| 0.0.14 · Motor QML único, modularización y escalado (incremental) | **M1 · Despiece y X11/XTest:** extraer catálogo/persistencia de `main_window.py` a `services/tile_catalog.py`, separar diálogos embebidos a `ui/dialogs/` y encapsular `libX11`/`libXtst`/`xprop` tras una capa común. **M2 · Contrato único y vistas QML:** implementar `WhaleController` + `TileListModel`, migrar `Quick` y `Classic` a QML y retirar las vistas heredadas en Qt Widgets (`Widget` y `Classic`), con `QT_QUICK_BACKEND=software` como respaldo. **M3 · Capa de sistema y escalado:** separar cortina de Silent Handoff, cabecera/energía, avisos y teclado de la vista principal, y validar fuentes, iconos, márgenes y navegación en `720p`, `1080p`, `1440p` y `2160p` (VNC `:2` y `test-ui-stability.py`). Durante esta etapa se conserva `QMainWindow` + `QQuickWidget` de forma transitoria como anfitrión de los diálogos de sistema. |
| 0.0.14.1 · `QQuickWindow` puro y overlays QML | Tras validar `0.0.14` y las mediciones de `0.0.13` en TV, portar fondo/partículas (`QQuickPaintedItem`), cortina de Silent Handoff y los diálogos del sistema (`ThemeOptions`, `TileManager`, `Bluetooth`, `IconPicker`, `TextKeyboard`, `PowerConfirmation`, `Resync`) a overlays QML sobre `QQuickWindow` puro, retirando `QtWidgets` de la ventana principal. |
| 0.0.15 · Consolidación | Instalación limpia en Debian 13, actualización conservando preferencias e `install.env`, rollback y regresión prolongada sobre el motor QML único. |
| 0.1.0 | Primera versión estable propuesta. |
| 0.2.0 · Temas y plugins externos | **Temas 3rd-party:** abrir el motor QML a paquetes externos (`theme.json` + `Main.qml`) cargados desde `~/.local/share/whale/themes/` sin tocar código del proyecto, bajo una API versionada (`api_version: 1`) y con fallback automático al tema integrado ante errores. **Plugins de datos (*Live Shelves*):** arquitectura fuera de proceso (*out-of-process* con timeout, JSON por `stdout` y caché local de carátulas en `~/.cache/whale/plugins/`) para mostrar filas dinámicas (p. ej. carátulas recientes de Jellyfin o amigos conectados) y acciones controladas sin bloquear el hilo gráfico ni el watchdog. |

## Silent Boot · preparado para ensayo físico

Revisados getty, PAM y Bash, y preparado el ensayo físico reversible en [NATIVE_LOGIN.md](NATIVE_LOGIN.md#ensayo-físico-de-silent-boot) (pendiente de autorización en TV/reinicio). El objetivo es mantener la pantalla en negro hasta el primer fotograma de Whale en EGLFS y evaluar un fundido de entrada, manteniendo visibles el login manual y la recuperación, y conservando registros, acceso administrativo, SSH y GRUB. La validación cubrirá arranque en frío, reinicio, apagado, fallos y reversión. Los cambios globales de GRUB, kernel o systemd requieren autorización específica.

Objetivos de medición orientativos según [TESTING](TESTING.md). Priorizar correcciones demostradas y mantener Python/PySide6 (Qt Quick/QML).