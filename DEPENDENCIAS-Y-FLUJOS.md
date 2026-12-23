# Dependencias y flujos de Whale Media GUI

Lee [AGENTS.md](AGENTS.md) y [docs/STATUS.md](docs/STATUS.md) al empezar. Usa la fila que corresponda a tu cambio y busca los símbolos indicados dentro del archivo. Consulta [arquitectura](docs/ARCHITECTURE.md) cuando el cambio cruce varios módulos y [pruebas](docs/TESTING.md) para elegir el entorno de verificación.

En las tablas, las rutas de módulos se indican respecto a `src/media_center/`. Las rutas de `tools/` y `packaging/` parten de la raíz del repositorio.

## Punto de entrada por cambio

| Si vas a cambiar… | Empieza aquí | Lee después solo si afecta a… |
|---|---|---|
| Catálogo, orden o conflictos de guardado | `ui/main_window.py`: `load_tile_catalog`, `CarouselHomePage._parse_order`, `_tile_write_lock` y `_save_tile_editor` | `MainWindow.open_tile_manager` y `save_managed_tiles` para revisiones, recarga y reinicio; `tools/test-tile-catalog.py` para compatibilidad y conflicto. |
| Validación de comandos y apertura de tiles | `TileManager.save_edit` en `ui/tile_manager.py`; `MainWindow._activate_app` y `services/applications.py` para ejecutar | `i18n.py` para avisos, `services/window_watch.py` y `services/query.py` para retorno en X11, `services/kiosk.py` para Firefox y `supervisor.py` si se cede la sesión física. |
| Carrusel, foco o cambio de tema | `MainWindow._build_home`, `move_focus`, `_focus_card` y `CarouselHomePage` en `ui/main_window.py` | `ui/quick_carousel.qml` para la vista Qt Quick. `ui/layout.toml`, `ui/responsive.py` y `ui/theme/style.qss` para geometría y estilo. |
| Fondos, partículas o suspensión visual | `ui/background.py` y `MainWindow.suspend_visuals` / `resume_visuals` | `ui/prerender_particles.py` para regiones y sprites, `ui/graphics.py` para el backend y `ui/transitions.py` para fundidos entre páginas. |
| Mando, Bluetooth o teclado en escritorio | `input/controller.py` y `handoff.py` | `input/resync.py`, `input/switch_controller.py` y `services/bluetooth.py` para reconexión. `input/desktop.py`, `input/desktop_hotkey.py`, `input/text_target.py` y `xfce_shortcuts.py` para X11, XTest, AT-SPI y atajos. |
| Reinicio y restauración del foco | `MainWindow.restart_interface`, `restore_supervised_tile` y `_focus_tile_by_id` | `supervisor.py`: `supervise_whale` crea el directorio temporal; `handoff.py` define `RESTART_FOCUS_PATH_ENV` y los códigos de salida. |
| Handoff o recuperación de Whale | `MainWindow._queue_session_handoff` y `_finish_session_handoff`; `supervisor.py`: `launch_eglfs`, `run_session_handoffs` | `drm_hotplug.py` para hotplug HDMI (`NETLINK_KOBJECT_UEVENT`) y reset DRM (`DPMS OFF` + `SetCrtc`), `ui/transitions.py` para `FadeCurtain` y el fundido de salida, `__main__.py` para disponibilidad, latidos y `SIGUSR1`, `xfce_session.py` y `session_processes.py` para sesiones hijas. [Alcance pendiente](docs/ROADMAP.md). |
| Inicio nativo, permisos o recuperación de consola | `install.sh`, `packaging/native-setup.sh` y [docs/NATIVE_LOGIN.md](docs/NATIVE_LOGIN.md) | `packaging/whale-getty.sh`, `whale-profile.sh`, `whale-login.sh`, `whale-first-check.sh`, reglas udev y unidades de `packaging/systemd/`. |
| Configuración, idioma o volúmenes | `config.py` y `config/defaults.toml` para ajustes; `i18n.py` para traducciones | `volume_launch.py`, `src/media_center/tools/volume_configurator.py` y `ops/ssd-monitor/` si afecta al automontaje. |

## Flujos que cruzan módulos

- **Arranque.** El lanzador X11 llama a `media_center`. El inicio nativo pasa por getty y el perfil hasta `whale-login.sh`, que ejecuta `media_center.supervisor` en EGLFS. El supervisor adquiere el bloqueo físico antes de preparar tty3. `__main__.py` construye la ventana y, cuando hay un descriptor de supervisión, anuncia que está visible y envía latidos.
- **Handoff.** La GUI prepara una solicitud con acción e ID de tile, libera el mando, funde a negro si está visible y cierra. El supervisor espera la salida, ejecuta la sesión temporal y limpia sus descendientes antes de relanzar Whale. El tile de retorno llega por `RETURN_TILE_ENV`. La recuperación puede reintentar EGLFS o usar X11 y LightDM según la configuración.
- **Reinicio por idioma, acento o tiles.** `restart_interface()` guarda el último ID de tile seleccionado en `focus.json` y sale con `RESTART_EXIT_STATUS`. `supervise_whale()` lanza otro proceso y le pasa la ruta mediante `WHALE_RESTART_FOCUS_PATH`. La ventana nueva consume el archivo y aplica el foco por ID. Si el tile se borró, queda la selección inicial.
- **Propiedad del mando.** El supervisor entrega la política al proceso destinatario. `Controller` filtra candidatos por sysfs, verifica sus capacidades y captura con evdev. Soltar el mando cierra el descriptor. El puente XFCE recibe la política por separado del escritorio. `labwc`, `cog` y Moonlight gestionan su entrada (`cage` ya no se usa en producción). El monitor de conexión es pasivo.
- **Persistencia de tiles.** En `~/.config/media-center-ui/`, `tiles.json` contiene el catálogo y `carousel-order.json` v2 contiene el orden por ID. Los órdenes antiguos se resuelven por nombre y se convierten al guardar. El editor captura ambas revisiones bajo el mismo bloqueo que usan el carrusel y la migración. Al guardar, un conflicto conserva el borrador y permite recargar. Cada escritura es atómica y, si falla el guardado del orden, se intenta restaurar el catálogo anterior.
- **Validación de comandos.** `TileManager.save_edit()` valida la sintaxis de comandos normales antes de aceptar el borrador. Ante un error conserva los cambios y devuelve el foco al campo. La disponibilidad del binario se comprueba al lanzar. El kiosco mantiene su ruta propia en `launch_web_kiosk()`.

## Dependencias de ejecución y verificación

- [pyproject.toml](pyproject.toml) declara Python, PySide6 y el extra Linux de evdev. [dependencies.md](dependencies.md) e [install.sh](install.sh) cubren los paquetes del sistema. Consulta solo la sección que corresponda a X11/XFCE, EGLFS/KMS, Bluetooth/AT-SPI o Moonlight/`labwc`/WPE (`cog` + `kiosk_bar`).
- **Catálogo y orden:** `PYTHONPATH=src python3 tools/test-tile-catalog.py`.
- **Supervisor y mando:** `PYTHONPATH=src python3 tools/test-controller-handoff.py`. Para instalación y reversión con servicios simulados, `bash tools/test-native-login.sh`.
- **Interfaz:** `PYTHONPATH=src python3 tools/test-ui-stability.py classic`, y repetir con `widget` y `quick`. Para validación visual usa VNC `:2` con perfil aislado. Las pruebas físicas de DRM, tty3 y mando requieren autorización específica.
