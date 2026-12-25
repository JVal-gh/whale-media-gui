# Changelog / Historial

## v0.0.14.4

### English

- **Main menu date & optional Host/IP display:**
  - Restore the formatted date next to the clock in `SystemHeader.qml` (`HH:mm   ·   VIE 25 DIC`, `headerClock`).
  - Add the **Mostrar host e IP en inicio** toggle in **Settings → Interface** (`ui/show_network_identity`, default off) wired through `WhaleController`, `Main.qml`, `QmlOptionsController`, and `QuickWindow` using `BackgroundQuery` (30 s polling, paused during sleep/close).
- **Unified selection highlight across all QML overlays:**
  - Bind `activeFillColor` to `whale.activeFillColor` across all 7 overlays (`ThemeOptionsOverlay`, `PowerConfirmationOverlay`, `ResyncOverlay`, `TextKeyboardOverlay`, `BluetoothOverlay`, `IconPickerOverlay`, `TileManagerOverlay`) to match the main menu and header.
- **Updater rollback fixes & sudo authentication modal:**
  - Make `pyproject.toml` the authoritative version source in `read_build_metadata()`, synthesize `release.json` in `_copy_direct_snapshot()` when missing, and remove stale `release.json` during rollback so the UI never reports a newer version after rolling back.
  - Restart with `RESTART_EXIT_STATUS` (`44`) after update/rollback so already-running supervisors never treat it as a crash, and refresh `PYTHONPATH` on `44`/`46`.
  - Add `updateSudoOverlay` (`services/updater.py`, `qml_overlays.py`, `ThemeOptionsOverlay.qml`) when an update modifies system files, defaulting to the current user with masked password entry and on-screen keyboard support.
  - Fix pre-existing `prerenderCancelBtn` `ReferenceError: focused is not defined` warning in `ThemeOptionsOverlay.qml`.
- **On-screen keyboard for Settings text fields:**
  - Embed `TextKeyboardOverlay` (`optionsInlineKeyboard`) inside `ThemeOptionsOverlay.qml`; with an Xbox controller connected, activating RGB/HEX or sudo user/password fields opens the on-screen keyboard with full D-pad/A/B routing.
- **Xbox controller & Cog browser fixes:**
  - Send `BrowserBack` (`Alt+Left` via `wtype`) on `B` (`BTN_EAST`) in Cog web browsing mode, keep `A` (`BTN_SOUTH`) as left-click, map right-stick click (`BTN_THUMBR`) to right-click, add `BTN_MIDDLE` to `UInputPointer` for `libinput` mouse compatibility, and fall back to `ABS_RZ` when `ABS_RY` is absent on Bluetooth Xbox controllers (`wayland_controller.py`, `controller.py`, `kiosk_bar.py`).
- **Verification:** Windows (`offscreen`/`software`) `test-updater.py` (OK), `test-kiosk-overlay.py` (**22/22**), `test-quick-window.py` (**15/15**), `test-qml-overlays.py` (**9/9**), `test-qml-views.py` (**8/8**).

### Español

- **Fecha en inicio y opción de Host/IP:**
  - Devuelve la fecha formateada junto al reloj en `SystemHeader.qml` (`HH:mm   ·   VIE 25 DIC`, `headerClock`).
  - Añade el interruptor **Mostrar host e IP en inicio** en **Ajustes → Interfaz** (`ui/show_network_identity`, desactivado por defecto) enlazado entre `WhaleController`, `Main.qml`, `QmlOptionsController` y `QuickWindow` mediante `BackgroundQuery` (refresco cada 30 s, pausado en suspensión/cierre).
- **Resalto de selección unificado en todos los overlays QML:**
  - Enlaza `activeFillColor` a `whale.activeFillColor` en los 7 overlays (`ThemeOptionsOverlay`, `PowerConfirmationOverlay`, `ResyncOverlay`, `TextKeyboardOverlay`, `BluetoothOverlay`, `IconPickerOverlay`, `TileManagerOverlay`) para equipararlos al menú principal y la cabecera.
- **Arreglos de rollback en el actualizador y modal de `sudo`:**
  - Prioriza `[project].version` de `pyproject.toml` en `read_build_metadata()`, sintetiza `release.json` en `_copy_direct_snapshot()` si falta y elimina `release.json` obsoleto al hacer rollback para evitar versiones falsas en Ajustes.
  - Reinicia con `RESTART_EXIT_STATUS` (`44`) tras actualizar/revertir para que supervisores ya en ejecución no lo traten como fallo, y refresca `PYTHONPATH` en `44`/`46`.
  - Añade el modal `updateSudoOverlay` (`services/updater.py`, `qml_overlays.py`, `ThemeOptionsOverlay.qml`) cuando una actualización modifica archivos de sistema, con usuario actual por defecto, contraseña enmascarada y soporte de teclado en pantalla.
  - Corrige el aviso preexistente `ReferenceError: focused is not defined` en `prerenderCancelBtn` dentro de `ThemeOptionsOverlay.qml`.
- **Teclado en pantalla en campos de texto de Ajustes:**
  - Integra `TextKeyboardOverlay` (`optionsInlineKeyboard`) en `ThemeOptionsOverlay.qml`; con mando Xbox conectado, activar los campos RGB/HEX o usuario/contraseña de `sudo` abre el teclado en pantalla con navegación completa por cruceta/`A`/`B`.
- **Arreglos de mando Xbox y navegador Cog:**
  - **`B` (`BTN_EAST`)** envía `BrowserBack` (`Alt+Left` vía `wtype`) en modo navegación web de Cog, **`A` (`BTN_SOUTH`)** mantiene clic izquierdo, **`BTN_THUMBR`** hace clic derecho, se añade `BTN_MIDDLE` en `UInputPointer` para compatibilidad con `libinput` y se añade fallback al eje **`ABS_RZ`** para el scroll del stick derecho por Bluetooth (`wayland_controller.py`, `controller.py`, `kiosk_bar.py`).
- **Verificación:** Windows (`offscreen`/`software`) `test-updater.py` (OK), `test-kiosk-overlay.py` (**22/22**), `test-quick-window.py` (**15/15**), `test-qml-overlays.py` (**9/9**), `test-qml-views.py` (**8/8**).

## v0.0.14.3

### English

- **In-UI repository updater and mandatory rollback (`⚙` → Updates):**
  - Add pure-stdlib `services/updater.py` supporting `install.sh` symlink slots (`current`/`previous`), direct folder installs (`rollback/previous`), and read-only Git checkout detection; checks GitHub releases/tags (`v*`) or configurable branch (`refactor/stability`), extracts `.tar.gz` safely, detects system-file hash changes (`install.sh`, udev, systemd), pre-validates (`compileall` + imports) before atomic switch, and writes `release.json` + `pending_boot.json`.
  - Integrate automatic rollback on failed boot in `supervisor.py` (`UPDATE_RESTART_STATUS = 46`, `_refresh_pythonpath_for_layout`, `handle_failed_boot`) and boot confirmation/notice in `quick_window.py` (`confirm_boot_ok`, `WHALE_AUTO_ROLLBACK_NOTICE`).
  - Add the **Actualizaciones** subpage, confirmation modal, busy overlay, and always-visible offline rollback action in `ThemeOptionsOverlay.qml` + `QmlOptionsController`, plus `release.json` generation in `install.sh`.
- **Header & gear menu polish:**
  - Move **Cerrar sesión** (`logout`, `⇥`) from the `⚙` header dropdown into `ThemeOptionsOverlay.qml` (5 actions remain in `SystemHeader.qml`: `⚙`, `×`, `☽`, `↻`, `⏻`).
  - Style the expanded `⚙` button with a darker shade of the active accent color (`expandedInactiveGear`) when focus/hover is on a dropdown item, keeping a clear visual distinction from the selected action.
- **Verification:** Windows (`offscreen`/`software`) `test-updater.py` (OK), `test-quick-window.py` (**12/12**), `test-qml-overlays.py` (**9/9**), `test-qml-views.py` (**8/8**), `test-system-layer.py` (**5/5**), `test-x11-layer.py` (**10/10**), `test-display-sleep.py` (**4/4**); NUC isolated `bash -n install.sh` and `test-updater.py` (**7/7**, including symlink atomic switch + rollback).

### Español

- **Actualizador integrado en la UI (`⚙` → Actualizaciones) con rollback obligatorio:**
  - Añade `services/updater.py` (solo biblioteca estándar) compatible con symlinks `current`/`previous` de `install.sh`, instalaciones directas (`rollback/previous`) y detección de repositorios Git de desarrollo en solo lectura; consulta releases/tags (`v*`) o rama configurable (`refactor/stability`), extrae `.tar.gz` de forma segura, avisa ante cambios en archivos de sistema (`install.sh`, udev, systemd), prevalida (`compileall` + importaciones) antes de conmutar atómicamente y escribe `release.json` + `pending_boot.json`.
  - Integra auto-rollback ante fallo de arranque en `supervisor.py` (`UPDATE_RESTART_STATUS = 46`, `_refresh_pythonpath_for_layout`, `handle_failed_boot`) y confirmación de arranque / aviso en `quick_window.py` (`confirm_boot_ok`, `WHALE_AUTO_ROLLBACK_NOTICE`).
  - Añade la subpágina **Actualizaciones**, modal de confirmación, overlay de progreso y botón permanente de rollback offline en `ThemeOptionsOverlay.qml` + `QmlOptionsController`, además de escribir `release.json` en `install.sh`.
- **Ajustes del menú engranaje (`⚙`):**
  - Mueve **Cerrar sesión** (`logout`, `⇥`) del desplegable de `⚙` a Ajustes (`ThemeOptionsOverlay.qml`), dejando 5 acciones en `SystemHeader.qml` (`⚙`, `×`, `☽`, `↻`, `⏻`).
  - Mantiene el botón `⚙` con un tono más oscuro del color de acento (`expandedInactiveGear`) cuando el menú está desplegado y la selección está en otra opción, diferenciándolo claramente del botón activo.
- **Verificación:** Windows (`offscreen`/`software`) `test-updater.py` (OK), `test-quick-window.py` (**12/12**), `test-qml-overlays.py` (**9/9**), `test-qml-views.py` (**8/8**), `test-system-layer.py` (**5/5**), `test-x11-layer.py` (**10/10**), `test-display-sleep.py` (**4/4**); NUC aislado `bash -n install.sh` y `test-updater.py` (**7/7**, incluyendo conmutación atómica por symlinks + rollback).

## v0.0.14.2

### English

- **Qt Quick OpenGL GIL deadlock fix:** set `QSG_RENDER_LOOP=basic` in `ui/graphics.py` (restored on exit from `graphics_startup()`) to prevent the Qt Quick threaded render loop from deadlocking with Python's GIL on Mesa Intel OpenGL (`eglfs` and `xcb`).
- **QML migration bugfixes & persistence:**
  - Fix physical wireless keyboard focus in Wayland floating shortcut menu and on-screen keyboard (`ui/kiosk_bar.py`: `KeyboardMode.EXCLUSIVE` on show, `NONE` on hide, `key-press-event` handling and temporary focus release for `wtype`).
  - Restore the bottom-right controller status and battery indicator widget (`Main.qml`, `qml_bridge.py`, `quick_window.py`) with 30 s polling paused during sleep/close.
  - Vertically center the carousel ribbon (`CarouselView.qml` and `Main.qml` `homeLoader`) while preserving responsive scaling and `classic` bottom anchoring.
  - Restore gear menu (`⚙`) staggered dropdown/caption animations and switch its highlight to the active accent color (`whale.accentColor` in `SystemHeader.qml`).
  - Restore the continuous 24×17 (408-color) HSV + grayscale color picker with live RGB/HEX synchronization in pure QML (`ThemeOptionsOverlay.qml`, `qml_overlays.py`), persisting the chosen accent immediately without requiring "Accept".
  - Fix automount volume configurator launch by implementing `launch_volume_configurator(window)` in `volume_launch.py` (handoff `volumes`, `native_display` notice, X11 `ApplicationService` launch).
  - Fix settings persistence across restarts/handoffs and initial theme selection highlight by enabling `persistSettings = True`, calling `loadFromSettings()` on overlay bind/open, and flushing with `settings.sync()` (`qml_overlays.py`, `ThemeOptionsOverlay.qml`, `quick_window.py`), plus verifying atomic `tiles.json`/`carousel-order.json` persistence.
- **UI & feature improvements:**
  - Redesign multi-option selection menus in `ThemeOptionsOverlay.qml` (radio cards, `ACTIVO` badges, switch pills, contextual subtitles, and 3×2 screen-sleep grid + DRM card across `720p`–`2160p`).
  - Add interactive web zoom for Cog (`−`, `100%`, `+` in `WaylandShortcutMenu` via `Ctrl+equal`/`Ctrl+minus`/`Ctrl+0` and `--zoom` / `clamp_web_zoom` in `services/kiosk.py`).
  - Add configurable Moonlight HiDPI UI scaling (`apps.moonlight_scale`, default `1.35`, clamped `0.75..2.5`) in `config.py`, `supervisor.py` and `services/applications.py`.
  - Add per-theme particle size control (`50%`–`500%`, `background/particle_scale`) visible only in particle modes, with hold-to-repeat `+`/`−`, in-memory sprite rebuilding (no extra files), and confirmation dialog + progress bar on release for `particles_prerender` (`prerender_particles.py`, `qml_background.py`, `BackgroundLayer.qml`, `qml_overlays.py`, `ThemeOptionsOverlay.qml`, `quick_window.py`).
- **Verification:** Windows (`offscreen`/`software`) `test-quick-window.py` (**12/12**), `test-qml-overlays.py` (**9/9**), `test-qml-management-overlays.py` (**4/4**), `test-qml-views.py` (**8/8**), `test-qml-background.py` (**6/6**), `test-responsive-metrics.py` (**4/4**), `test-system-layer.py` (**5/5**), `test-x11-layer.py` (**10/10**), `test-display-sleep.py` (**4/4**), `test-kiosk-overlay.py` (**22/22**); NUC isolated `test-kiosk-overlay.py` (**22/22**) and Moonlight tests in `test-controller-handoff.py`. Deployed to `/home/user/whale-native/src/media_center/` with SHA-256 and `py_compile` verified.

### Español

- **Fix deadlock GIL en Qt Quick OpenGL:** fija `QSG_RENDER_LOOP=basic` en `ui/graphics.py` (restaurado al salir de `graphics_startup()`) para evitar el deadlock del `threaded render loop` con el GIL de Python en Mesa Intel OpenGL (`eglfs` y `xcb`).
- **Correcciones tras migración QML y persistencia:**
  - Corrige el foco de teclado físico inalámbrico en el menú flotante y teclado virtual Wayland (`ui/kiosk_bar.py`: `KeyboardMode.EXCLUSIVE` al mostrar, `NONE` al ocultar, `key-press-event` y liberación temporal de foco para `wtype`).
  - Restaura el widget de estado y batería del mando en la esquina inferior derecha (`Main.qml`, `qml_bridge.py`, `quick_window.py`) con sondeo cada 30 s pausado en suspensión/cierre.
  - Centra verticalmente el carrusel (`CarouselView.qml` y `homeLoader` en `Main.qml`) conservando escalado responsive y anclaje inferior en `classic`.
  - Restaura las animaciones escalonadas de desplegado/caption del menú engranaje (`⚙`) y aplica el color de acento activo (`whale.accentColor` en `SystemHeader.qml`).
  - Restaura el selector de color continuo 24×17 (408 colores HSV + grises) con sincronización RGB/HEX en QML puro (`ThemeOptionsOverlay.qml`, `qml_overlays.py`), conservando y guardando el color elegido incluso sin pulsar «Aceptar».
  - Corrige la apertura del configurador de volúmenes implementando `launch_volume_configurator(window)` en `volume_launch.py` (handoff `volumes`, aviso en `native_display` sin handoff y lanzamiento vía `ApplicationService` en X11).
  - Corrige la persistencia de ajustes entre reinicios/handoffs y la selección inicial de tema activando `persistSettings = True`, llamando a `loadFromSettings()` al abrir/enlazar y haciendo `settings.sync()` (`qml_overlays.py`, `ThemeOptionsOverlay.qml`, `quick_window.py`), además de verificar la persistencia atómica de `tiles.json` y `carousel-order.json`.
- **Mejoras de interfaz y funcionalidades:**
  - Rediseña los menús de selección de varios elementos en `ThemeOptionsOverlay.qml` (tarjetas con radio, badges `ACTIVO`, switch pills, subtítulos y rejilla `3×2` para tiempo de apagado + tarjeta DRM en `720p`–`2160p`).
  - Añade zoom web interactivo en Cog (`−`, `100%`, `+` en `WaylandShortcutMenu` mediante `Ctrl+equal`/`Ctrl+minus`/`Ctrl+0` y `--zoom` / `clamp_web_zoom` en `services/kiosk.py`).
  - Añade escala HiDPI configurable para la interfaz de Moonlight (`apps.moonlight_scale`, por defecto `1.35`, acotada `0.75..2.5`) en `config.py`, `supervisor.py` y `services/applications.py`.
  - Añade ajuste de tamaño de partículas por tema (`50%`–`500%`, `background/particle_scale`) visible solo en modos partículas, con repetición al mantener pulsado `+`/`−`, regeneración de sprites en memoria (sin crear ficheros adicionales) y confirmación + barra de progreso al soltar en `particles_prerender` (`prerender_particles.py`, `qml_background.py`, `BackgroundLayer.qml`, `qml_overlays.py`, `ThemeOptionsOverlay.qml`, `quick_window.py`).
- **Verificación:** Windows (`offscreen`/`software`) `test-quick-window.py` (**12/12**), `test-qml-overlays.py` (**9/9**), `test-qml-management-overlays.py` (**4/4**), `test-qml-views.py` (**8/8**), `test-qml-background.py` (**6/6**), `test-responsive-metrics.py` (**4/4**), `test-system-layer.py` (**5/5**), `test-x11-layer.py` (**10/10**), `test-display-sleep.py` (**4/4**), `test-kiosk-overlay.py` (**22/22**); NUC aislado `test-kiosk-overlay.py` (**22/22**) y pruebas de Moonlight en `test-controller-handoff.py`. Desplegado en `/home/user/whale-native/src/media_center/` con SHA-256 y `py_compile` verificados.

## v0.0.14.1

### English

- **M4-A · Pure `QQuickWindow` host:** add `ui/qml/Main.qml`, `ui/qml/SystemHeader.qml` and `ui/quick_window.py` (`QuickWindow` on `QGuiApplication`) as the default host in `__main__.py` (`--legacy-window` retains `MainWindow` temporarily). Complete focus/navigation parity (`carousel` vs `classic`), reorder exit with `A`, carousel click-to-select, deferred overlay open/close with generation guard, sleep/wake input suppression (`MouseMove` <500 ms, key autorepeat until `KeyRelease`, held controller direction), `SIGUSR1` restart (`44`) with `focus.json`, and lazy/decoupled imports so neither `PySide6.QtWidgets` nor `PySide6.QtQuickWidgets` loads in `sys.modules` at default startup (`load_layout_config()` moved to `ui/responsive.py`).
- **M4-B · QML background and particles:** add `ui/qml_background.py` (`WhaleBackgroundItem`, pure `QtGui` blur, `Whale.Background 1.0`) and `ui/qml/BackgroundLayer.qml`, plus optional `accent` parameter in `PrerenderParticles`.
- **M4-C & M4-D · Self-contained QML overlays:** add `ui/qml_overlays.py` (`Whale.Overlays 1.0`) and `ui/qml_management_overlays.py` (lazy `dbus`), plus `PowerConfirmationOverlay.qml`, `ResyncOverlay.qml`, `TextKeyboardOverlay.qml`, `ThemeOptionsOverlay.qml`, `IconPickerOverlay.qml`, `TileManagerOverlay.qml` and `BluetoothOverlay.qml`. Include `ui/qml/overlays/*.qml` in `pyproject.toml`.
- **M4-E · Regression tests and docs:** add `tools/test-qml-background.py` (**5/5 OK**), `tools/test-qml-overlays.py` (**5/5 OK**), `tools/test-qml-management-overlays.py` (**4/4 OK**), and `tools/test-quick-window.py` (**7/7 OK**). Verified on Windows (`offscreen`/`software`) and NUC (isolated suites, `SIGUSR1` → `44`, and `Xtigervnc :2` default host startup).

### Español

- **M4-A · Host `QQuickWindow` puro:** añade `ui/qml/Main.qml`, `ui/qml/SystemHeader.qml` y `ui/quick_window.py` (`QuickWindow` sobre `QGuiApplication`) como host por defecto en `__main__.py` (`--legacy-window` conserva `MainWindow` temporalmente). Completa navegación `carousel`/`classic`, salida de reordenación con `A`, clic en tile no seleccionado de `carousel`, apertura/cierre diferido de overlays con generación, supresión de entrada al despertar (`MouseMove` <500 ms, autorrepetición de tecla hasta `KeyRelease` y dirección de mando mantenida), reinicio `SIGUSR1` (`44`) con `focus.json` e imports perezosos/desacoplados para que ni `PySide6.QtWidgets` ni `PySide6.QtQuickWidgets` se carguen en `sys.modules` en el arranque por defecto (`load_layout_config()` movido a `ui/responsive.py`).
- **M4-B · Fondo y partículas QML:** añade `ui/qml_background.py` (`WhaleBackgroundItem`, blur puro `QtGui`, `Whale.Background 1.0`) y `ui/qml/BackgroundLayer.qml`, además del parámetro opcional `accent` en `PrerenderParticles`.
- **M4-C y M4-D · Overlays QML autocontenidos:** añade `ui/qml_overlays.py` (`Whale.Overlays 1.0`) y `ui/qml_management_overlays.py` (`dbus` perezoso), junto a `PowerConfirmationOverlay.qml`, `ResyncOverlay.qml`, `TextKeyboardOverlay.qml`, `ThemeOptionsOverlay.qml`, `IconPickerOverlay.qml`, `TileManagerOverlay.qml` y `BluetoothOverlay.qml`. Incluye `ui/qml/overlays/*.qml` en `pyproject.toml`.
- **M4-E · Regresión y documentación:** añade `tools/test-qml-background.py` (**5/5 OK**), `tools/test-qml-overlays.py` (**5/5 OK**), `tools/test-qml-management-overlays.py` (**4/4 OK**) y `tools/test-quick-window.py` (**7/7 OK**). Validado en Windows (`offscreen`/`software`) y en el NUC (suites aisladas, `SIGUSR1` → `44` y arranque por defecto en `Xtigervnc :2`).

## v0.0.14

### English

- **M1 · Modular split and X11/XTest wrapper:** extract tile catalog/locking/order persistence to `services/tile_catalog.py`, shared UI components to `ui/widgets.py`, embedded dialogs to `ui/dialogs/` (`theme_options.py`, `resync_panel.py`, `power_confirmation.py`, `tile_dialogs.py`), and centralize `libX11`/`libXtst`/`libXfixes`/`xprop` in `x11.py` (migrating 6 consumers). Add `tools/test-x11-layer.py` (**10/10 OK**) and keep `tools/test-tile-catalog.py` (**14/14 OK**).
- **M2 · Single QML engine (`WhaleController` + `TileListModel`):** add `ui/qml_bridge.py`, `ui/qml/CarouselView.qml` and `ui/qml/ClassicGridView.qml`; retire `ui/quick_carousel.qml`, `CarouselScrollArea`, `CarouselTile`, `ThemeTile`, the experimental carousel toggle and the `widget` test mode (`MediaCard` renamed to transitional `OptionCard` for QWidget dialogs until `0.0.14.1`). Add automatic `QT_QUICK_BACKEND=software` fallback in `ui/graphics.py` and `create_quick_view()`. Add `tools/test-qml-views.py` (**6/6 OK**).
- **M3 · Responsive scaling (`720p`–`2160p`) and decoupled system layer:** add `compute_scale()` and `responsive_metrics()` in `ui/responsive.py`, `ui/qml/ThemeMetrics.qml` (fixing `ClassicGridView.qml` compact-mode anchor stretching with direct `x`/`y`/`width` positioning), `ui/system_layer.py` (`SystemHeader`, `RuntimeNoticeBanner`, `SystemCurtainController`, `SystemKeyboardController`), and 4K `requested_size` icon rendering in `accent.py` / `TileIconProvider`. Add `tools/test-responsive-metrics.py` (**4/4 OK**) and `tools/test-system-layer.py` (**5/5 OK**).
- **M5 · Base QML packaging and multi-resolution VNC regression:** make Qt Quick/QML packages mandatory in `install.sh` and `dependencies.md` (EN/ES), update active command lists in `docs/TESTING.md`, remove obsolete `tools/quick-carousel-prototype.py`, extend `tools/test-ui-stability.py` with configurable resolution and scale checks, and verify `classic` and `quick` (exact-black `check_handoff`) in `Xtigervnc :2` across `1280x720`, `1920x1080`, `2560x1440` and `3840x2160`.

### Español

- **M1 · Despiece modular y capa X11/XTest:** extrae catálogo/bloqueo/orden a `services/tile_catalog.py`, componentes compartidos a `ui/widgets.py`, diálogos embebidos a `ui/dialogs/` (`theme_options.py`, `resync_panel.py`, `power_confirmation.py`, `tile_dialogs.py`), y encapsula `libX11`/`libXtst`/`libXfixes`/`xprop` en `x11.py` (6 consumidores migrados). Añade `tools/test-x11-layer.py` (**10/10 OK**) y mantiene `tools/test-tile-catalog.py` (**14/14 OK**).
- **M2 · Motor QML único (`WhaleController` + `TileListModel`):** añade `ui/qml_bridge.py`, `ui/qml/CarouselView.qml` y `ui/qml/ClassicGridView.qml`; retira `ui/quick_carousel.qml`, `CarouselScrollArea`, `CarouselTile`, `ThemeTile`, la casilla experimental y el modo `widget` (`MediaCard` pasa a `OptionCard` transitorio en diálogos QWidget hasta `0.0.14.1`). Añade respaldo automático `QT_QUICK_BACKEND=software` en `ui/graphics.py` y `create_quick_view()`. Añade `tools/test-qml-views.py` (**6/6 OK**).
- **M3 · Escalado responsive (`720p`–`2160p`) y capa de sistema separada:** añade `compute_scale()` y `responsive_metrics()` en `ui/responsive.py`, `ui/qml/ThemeMetrics.qml` (corrigiendo el estirado de anclas `compact` en `ClassicGridView.qml` mediante `x`/`y`/`width` directos), `ui/system_layer.py` (`SystemHeader`, `RuntimeNoticeBanner`, `SystemCurtainController`, `SystemKeyboardController`), e iconos `requested_size` para 4K en `accent.py` / `TileIconProvider`. Añade `tools/test-responsive-metrics.py` (**4/4 OK**) y `tools/test-system-layer.py` (**5/5 OK**).
- **M5 · Empaquetado QML base y regresión VNC multi-resolución:** mueve los módulos Qt Quick/QML a los requisitos base en `install.sh` y `dependencies.md` (EN/ES), actualiza los comandos vigentes en `docs/TESTING.md`, retira el obsoleto `tools/quick-carousel-prototype.py`, amplía `tools/test-ui-stability.py` con resolución y verificación de escala, y valida `classic` y `quick` (`check_handoff` negro exacto) en `Xtigervnc :2` a `1280x720`, `1920x1080`, `2560x1440` y `3840x2160`.

## v0.0.13.4

### English

- Fix floating desktop menu crash (`AsyncQuery` / `.finished` → `BackgroundQuery` / `.ready`) in `src/media_center/xfce_shortcuts.py`, call `raise_()` in `src/media_center/ui/return_hint.py`, and add a regression test in `tools/test-controller-handoff.py` (**39/39 OK**).
- Add unified, toolkit-agnostic keyboard backend `src/media_center/ui/keyboard_backend.py` (`KeyboardBackend`), adapt `TextKeyboard` and decouple `FloatingKeyboard` from `ShortcutMenu`, and redesign `kiosk_bar.py` (`KioskBar` top hint, `WaylandShortcutMenu`, `WaylandKeyboard`). Add the **Keyboard** option (`keyboard/close_on_accept`, default `False`).
- Add Xbox controller bridge for Wayland/Cog (`src/media_center/input/wayland_controller.py` with `evdev` + `UInputPointer`), scope `WHALE_CONTROLLER_POLICY` to `kiosk_bar` in `services/kiosk.py` and `supervisor.py`, install `packaging/72-whale-uinput.rules` from `install.sh`, and expand `tools/test-kiosk-overlay.py` (**17/17 OK**).
- Simplify `docs/STATUS.md` with a new `Tipo` column (`bugfix`, `development`, `testing`, `system`) and update `README.md`, `README.es.md`, `DEPENDENCIAS-Y-FLUJOS.md`, and `docs/TESTING.md`.

Pending physical validation on TV: Xbox controller in `labwc` + `cog` with `uinput`, HDMI 2.0 hotplug recovery, hidden cursor and gear dropdown, Moonlight open/return timing, WPE/Cog at 4K60, QML `x` measurement on EGLFS, and Silent Boot.

### Español

- Corrige el crash del menú flotante de escritorio (`AsyncQuery` / `.finished` → `BackgroundQuery` / `.ready`) en `src/media_center/xfce_shortcuts.py`, añade `raise_()` en `src/media_center/ui/return_hint.py` y una prueba de regresión en `tools/test-controller-handoff.py` (**39/39 OK**).
- Añade el backend de teclado unificado y agnóstico del motor gráfico `src/media_center/ui/keyboard_backend.py` (`KeyboardBackend`), adapta `TextKeyboard`, desacopla `FloatingKeyboard` de `ShortcutMenu` y rediseña `kiosk_bar.py` (aviso superior `KioskBar`, `WaylandShortcutMenu` y `WaylandKeyboard`). Añade la opción **Teclado** (`keyboard/close_on_accept`, por defecto `False`).
- Añade el puente de mando Xbox para Wayland/Cog (`src/media_center/input/wayland_controller.py` con `evdev` + `UInputPointer`), acota `WHALE_CONTROLLER_POLICY` solo a `kiosk_bar` en `services/kiosk.py` y `supervisor.py`, instala `packaging/72-whale-uinput.rules` desde `install.sh` y amplía `tools/test-kiosk-overlay.py` (**17/17 OK**).
- Simplifica `docs/STATUS.md` añadiendo la columna `Tipo` (`bugfix`, `development`, `testing`, `system`) y actualiza `README.md`, `README.es.md`, `DEPENDENCIAS-Y-FLUJOS.md` y `docs/TESTING.md`.

Pendiente de validación física en TV: mando Xbox en `labwc` + `cog` con `uinput`, recuperación hotplug HDMI 2.0, cursor oculto y desplegable de `⚙`, tiempos de apertura/retorno de Moonlight, WPE/Cog a 4K60, medición de `x` en EGLFS y Silent Boot.

## v0.0.13.3a

### English

- Add optional HTTPS LAN proxy for Portainer (`opt/portainer-lan-proxy/`) backed by a system-trusted local CA, `/ca.crt` and `/install-ca-windows.cmd` download endpoints, optional Cockpit integration (`--install-cockpit-link` / `--no-cockpit-link`), and persisted `install.env` with `--reapply` support. Verified on the NUC (`whale-portainer-proxy.service` on `:9444`).
- Fix Xbox controller detection in the floating desktop menu (`Ctrl+Alt+M`) in `src/media_center/xfce_shortcuts.py`: connect `controller.connected`/`unavailable`, read battery asynchronously (`xbox_battery` + `AsyncQuery` on open and every 60 s), update `DesktopReturnHint` dynamically, and close the menu with the `B` button.
- Update `README.md`, `README.es.md`, `DEPENDENCIAS-Y-FLUJOS.md`, `docs/TESTING.md` and clean up completed entries in `docs/STATUS.md`.

### Español

- Añade proxy LAN HTTPS opcional para Portainer (`opt/portainer-lan-proxy/`) con CA local confiable para el sistema, endpoints de descarga `/ca.crt` y `/install-ca-windows.cmd`, integración opcional con Cockpit (`--install-cockpit-link` / `--no-cockpit-link`) y persistencia `install.env` con soporte `--reapply`. Verificado en el NUC (`whale-portainer-proxy.service` en `:9444`).
- Corrige la detección del mando Xbox en el menú flotante de escritorio (`Ctrl+Alt+M`) en `src/media_center/xfce_shortcuts.py`: conecta `controller.connected`/`unavailable`, lee la batería de forma asíncrona (`xbox_battery` + `AsyncQuery` al abrir y cada 60 s), actualiza `DesktopReturnHint` dinámicamente y permite cerrar el menú con el botón `B`.
- Actualiza `README.md`, `README.es.md`, `DEPENDENCIAS-Y-FLUJOS.md`, `docs/TESTING.md` y limpia entradas completadas en `docs/STATUS.md`.

## v0.0.13.3

### English

- Harden `supervisor.py` QoS and stability: share `DRM_HOTPLUG_RESTART_STATUS` from `handoff.py`, cap internal restarts (`44`/`45`) at 5 within 30 s to stop reboot loops, clear stale `WHALE_SESSION_FAILED`/`WHALE_RETURN_TILE_ID` on internal restarts, rotate `supervisor.log` (`2 MiB`) automatically between restarts and handoffs, add a 5 s timeout and non-masking error handling in `native_keyboard_mode()`, keep monitoring DRM hotplug after early `ready_fd` EOF, log status `45` at `INFO` level, and strip all internal Whale env vars (`_WHALE_INTERNAL_ENV`) when launching Moonlight.
- Close the netlink socket in `drm_hotplug.py` if `setblocking()` or `bind()` fails, update the `session_processes.py` docstring from `Cage` to `labwc`, and document DRM restarts and log rotation in `docs/SUPERVISOR.md`.
- Verified with 7 new regression tests in `tools/test-controller-handoff.py` (**38/38 OK** on the NUC).

### Español

- Refuerza la calidad de servicio (QoS) y estabilidad en `supervisor.py`: comparte `DRM_HOTPLUG_RESTART_STATUS` desde `handoff.py`, limita los reinicios internos (`44`/`45`) a 5 en 30 s para cortar bucles, limpia `WHALE_SESSION_FAILED`/`WHALE_RETURN_TILE_ID` obsoletos en reinicios internos, rota automáticamente `supervisor.log` (`2 MiB`) entre reinicios y handoffs, añade timeout de 5 s y manejo sin enmascarar excepciones en `native_keyboard_mode()`, mantiene la monitorización DRM hotplug tras el cierre temprano de `ready_fd`, registra la salida `45` como `INFO` y limpia todas las variables internas de Whale (`_WHALE_INTERNAL_ENV`) al lanzar Moonlight.
- Cierra explícitamente el socket netlink en `drm_hotplug.py` si falla `setblocking()` o `bind()`, actualiza el docstring de `session_processes.py` de `Cage` a `labwc` y documenta los reinicios DRM y la rotación de log en `docs/SUPERVISOR.md`.
- Validado con 7 nuevas pruebas de regresión en `tools/test-controller-handoff.py` (**38/38 OK** en el NUC).

## v0.0.13.2

### English

- Add a floating overlay menu and on-screen keyboard (`kiosk_bar.py`, `GtkLayerShell` `Layer.OVERLAY`, `KeyboardMode.NONE`, `SIGUSR1`, `--no-menu`, QWERTY/symbols/accents with `wtype`) for WebKit/Cog sessions, toggled via `kiosk/overlay_controls` in Options. Verified with `tools/test-kiosk-overlay.py` (9/9) and in VNC `:2`.
- Add a display sleep button (`☽`) next to logout (`carousel` and `classic`), the new **Display** subpage in `ThemeOptionsDialog` (`screen/sleep_minutes` and `screen/drm_wake_reset` with `DRM_HOTPLUG_RESTART_STATUS = 45` toward `supervisor.py` on EGLFS), translations and `tools/test-display-sleep.py` (4/4).
- Update `ROADMAP.md` to reflect real `tty3`/autologin and LightDM fallback verification on hardware, `labwc` + `cog` + `kiosk_bar` migration and `v0.0.13.1` progress.

Pending physical validation on TV: HDMI 2.0 hotplug recovery, hidden cursor and gear dropdown, display sleep/wake, kiosk overlay/OSK, Moonlight timing/return and WPE/Cog 4K60/input.

### Español

- Añade menú flotante y teclado en pantalla (`kiosk_bar.py`, `GtkLayerShell` `Layer.OVERLAY`, `KeyboardMode.NONE`, `SIGUSR1`, `--no-menu`, QWERTY/símbolos/tildes con `wtype`) en sesiones WebKit/Cog, activable desde `kiosk/overlay_controls` en Opciones. Validado con `tools/test-kiosk-overlay.py` (9/9) y en VNC `:2`.
- Añade el botón de suspensión de pantalla (`☽`) junto a cerrar sesión (`carousel` y `classic`), la nueva subpágina **Pantalla** en `ThemeOptionsDialog` (`screen/sleep_minutes` y `screen/drm_wake_reset` con `DRM_HOTPLUG_RESTART_STATUS = 45` hacia `supervisor.py` en EGLFS), traducciones y `tools/test-display-sleep.py` (4/4).
- Actualiza `ROADMAP.md` para reflejar la verificación real en hardware de `tty3`/autologin y el fallback a LightDM, la migración a `labwc` + `cog` + `kiosk_bar` y el avance de `v0.0.13.1`.

Pendiente de validación física en TV: recuperación hotplug HDMI 2.0, cursor oculto y desplegable del engranaje, suspensión/despertar de pantalla, menú flotante/OSK en kiosco, tiempos/retorno de Moonlight y WPE/Cog 4K60/entrada.

## v0.0.13.1

### English

- Hide the mouse cursor in Whale by default on EGLFS (`QT_QPA_EGLFS_HIDECURSOR=1`) and centralize cursor hiding (`_set_cursor_hidden`) in `MainWindow`, restoring it on desktop exit or close.
- Add Reboot (`↻`) and Shutdown (`⏻`) buttons to the gear dropdown (`header_dropdown` floating container) with keyboard/controller/mouse navigation, translations and `PowerConfirmationDialog`.
- Scale `kiosk_bar`, `labwc` menus/OSD and `cog` (`--scale=FACTOR`) responsively across 1080p–4K; fix GTK3 contrast on the "Back to Whale" button and the `Gtk-CRITICAL` warning on `SIGTERM`.
- Add automatic HDMI 2.0 (4K60 SCDC) recovery on EGLFS via `drm_hotplug.py` (`DrmHotplugMonitor` on `NETLINK_KOBJECT_UEVENT` + sysfs `disconnected→connected`, `DPMS OFF` + `drmModeSetCrtc(fb=0)` reset without consuming failure retries, and `SIGUSR1` restart preserving the selected tile by ID).
- Start the session D-Bus/portals (GTK and Desktop) inside `labwc` for Moonlight, removing the ~25 s portal timeout in headless tests.

Pending physical validation on TV: HDMI 2.0 hotplug recovery, hidden cursor and gear dropdown, Moonlight open/return timing, WPE/Cog at 4K60/input, and the Xbox controller fix in the floating desktop menu (`Ctrl+Alt+M`).

### Español

- Oculta el cursor del ratón en Whale por defecto en EGLFS (`QT_QPA_EGLFS_HIDECURSOR=1`) y centraliza la ocultación (`_set_cursor_hidden`) en `MainWindow`, restaurándolo al salir al escritorio o cerrar.
- Añade los botones Reiniciar (`↻`) y Apagar (`⏻`) al desplegable del engranaje (`header_dropdown` flotante) con navegación por teclado, mando y ratón, traducciones y `PowerConfirmationDialog`.
- Escala de forma responsive `kiosk_bar`, los menús/OSD de `labwc` y `cog` (`--scale=FACTOR`) entre 1080p y 4K; corrige el contraste GTK3 del botón «Volver a Whale» y el aviso `Gtk-CRITICAL` en `SIGTERM`.
- Añade recuperación automática de HDMI 2.0 (4K60 SCDC) en EGLFS mediante `drm_hotplug.py` (`DrmHotplugMonitor` sobre `NETLINK_KOBJECT_UEVENT` + sysfs `disconnected→connected`, reseteo `DPMS OFF` + `drmModeSetCrtc(fb=0)` sin consumir intentos de fallo y reinicio con `SIGUSR1` conservando el tile por ID).
- Inicia el bus D-Bus/portales (GTK y Desktop) dentro de `labwc` para Moonlight, eliminando el retardo de ~25 s por timeout de portal en pruebas headless.

Pendiente de validación física en TV: recuperación hotplug HDMI 2.0, cursor oculto y desplegable del engranaje, tiempos de apertura/retorno de Moonlight, WPE/Cog a 4K60/entrada y la detección del mando Xbox en el menú flotante de escritorio (`Ctrl+Alt+M`).

## v0.0.13

### English

- Replace Cage with `labwc` 0.8.3 plus a minimal Wayland top bar (`kiosk_bar`) and `cog` for `--web-kiosk` sessions with persistent SQLite cookies. Isolate D-Bus/portal env vars so Jellyfin opens cleanly on TV.
- Validate Moonlight over `labwc` (VA-API HEVC 10-bit) and clean Silent Handoff on `tty3` with XFCE (no console output or cursor).
- Synchronize Qt before closing on supervised handoff so the final black curtain frame is exact (`test-ui-stability.py` 15/15 PASS across `classic`, `widget` and `quick`).
- Create the About options subpage on first visit, lowering initial Options open time (`classic` 211→170 ms, `widget` 200→172 ms, `quick` 228→156 ms).
- Freeze QML carousel strip motion while `suspend_visuals()` is active (`quick_carousel.qml`, `main_window.py`). Verified with `test-tile-catalog.py` 13/13, `test-ui-stability.py` 15/15 and 5 cycles on physical `eglfs`/`eglfs_kms`.
- Add performance benchmarking scripts (`bench-0013*.py`) and the WPE/Cog audit module (`wpe_audit/`).

Pending: remove ~25 s D-Bus `org.freedesktop.portal.FileChooser` timeout in Moonlight Flatpak, physical LightDM recovery, 4K60/input validation for WPE/Cog, and upcoming UI tasks (hide cursor in Whale, responsive WebKit/Cog and `kiosk_bar`, shutdown/reboot in gear menu, Xbox detection in `Ctrl+Alt+M`).

### Español

- Sustituye Cage por `labwc` 0.8.3 junto a una barra superior Wayland minimalista (`kiosk_bar`) y `cog` para sesiones `--web-kiosk` con cookies SQLite persistentes. Aísla variables de D-Bus/portal para que Jellyfin abra correctamente en la TV.
- Valida Moonlight sobre `labwc` (VA-API HEVC 10-bit) y Silent Handoff limpio en `tty3` con XFCE (sin salida de consola ni cursor).
- Sincroniza Qt antes de cerrar en los traspasos supervisados para garantizar un último fotograma negro exacto (`test-ui-stability.py` 15/15 PASS en `classic`, `widget` y `quick`).
- Crea la subpágina «Acerca de» en la primera visita, reduciendo el tiempo de apertura inicial de Opciones (`classic` 211→170 ms, `widget` 200→172 ms, `quick` 228→156 ms).
- Congela el movimiento de la cinta QML mientras `suspend_visuals()` está activo (`quick_carousel.qml`, `main_window.py`). Verificado con `test-tile-catalog.py` 13/13, `test-ui-stability.py` 15/15 y 5 ciclos en `eglfs`/`eglfs_kms` físico.
- Añade los scripts de medición de rendimiento (`bench-0013*.py`) y el módulo de auditoría WPE/Cog (`wpe_audit/`).

Pendiente: quitar el retardo de ~25 s por timeout D-Bus `org.freedesktop.portal.FileChooser` en Moonlight Flatpak, recuperación física de LightDM, validación 4K60/entrada de WPE/Cog y próximas tareas de interfaz (ocultar cursor en Whale, responsive de WebKit/Cog y `kiosk_bar`, apagar/reiniciar en el menú del engranaje y detección del mando Xbox en `Ctrl+Alt+M`).

## v0.0.11.3

### English

- Validate the tile catalog on load and keep intact entries when some records are malformed. Preserve the original file on partial recovery or an unsupported schema.
- Save carousel order by stable tile ID. Detect editor and carousel write conflicts so stale drafts cannot silently overwrite newer data.
- Preserve the selected tile by ID across session handoffs and interface restarts. Reject invalid commands in the tile editor with the draft and focus intact.
- Fade to black before supervised shutdown, restart or return from X11 fallback. The supervisor still waits for the previous process to exit before opening the next session.

Validated in isolated tests with temporary profiles and VNC. Physical validation remains pending for the last EGLFS frame on the TV, DRM and tty3 transitions, real LightDM recovery, and Xbox controller capture and reconnection across XFCE and Moonlight/Cage handoffs. The controller scan benchmark with an accessible Xbox is also pending.

### Español

- Valida el catálogo al cargar y conserva las entradas correctas cuando otras son inválidas. Preserva el archivo original tras una recuperación parcial o ante un esquema incompatible.
- Guarda el orden del carrusel por ID estable y detecta conflictos de escritura para evitar que un borrador antiguo sobrescriba cambios de otra sesión.
- Restaura la selección por ID tras un traspaso o reinicio de la interfaz. Rechaza comandos inválidos en el editor conservando el borrador y el foco.
- Funde a negro antes de cerrar para una transición supervisada, reiniciar la interfaz o volver desde X11-Fallback. El supervisor espera la salida del proceso anterior antes de abrir la siguiente sesión.

Validado en pruebas aisladas con perfiles temporales y VNC. Quedan pendientes el último fotograma de EGLFS en la TV, las transiciones DRM y tty3, la recuperación con LightDM real y la captura y reconexión del mando Xbox al pasar entre Whale, XFCE y Moonlight/Cage. También falta repetir la medición del escaneo con un Xbox accesible.

## v0.0.11.2

### English

- Recover from an unexpected EGLFS exit after startup or from 30 seconds without a Qt heartbeat. Restart Whale cleanly when the accent, language or tiles change.
- Hold an exclusive lock on the physical output through Whale, XFCE and Cage handoffs. Reap descendants left behind by a dedicated session. VNC and nested tests can run independently.
- Scope controller capture to the intended process so XFCE terminals and VNC tests do not acquire it by inheritance. Standalone X11 accepts an explicit capture policy.
- Filter controller candidates through sysfs and prioritize the last verified device. In 300 NUC scans without an accessible Xbox controller, p95 fell from 52.052 ms to 1.686 ms.
- Save the tile catalog atomically and preserve alpha during carousel color transitions.
- Passed 24 automated checks, native-launcher tests with simulated services, and VNC tests for classic, widget and quick. Physical EGLFS and Xbox handoffs remain to be verified.

### Español

- Recupera EGLFS tras una salida inesperada o tras 30 segundos sin pulso de Qt. Reinicia Whale por la vía normal al cambiar el acento, el idioma o los tiles.
- Reserva en exclusiva la salida física durante los traspasos entre Whale, XFCE y Cage. Limpia los procesos descendientes de las sesiones dedicadas. VNC y las pruebas anidadas pueden ejecutarse por separado.
- Limita la captura del mando al proceso autorizado para que las terminales de XFCE y VNC no la hereden. El modo X11 independiente acepta una política explícita.
- Filtra candidatos mediante sysfs y prioriza el último dispositivo verificado. En 300 escaneos en el NUC sin un Xbox accesible, el p95 bajó de 52,052 ms a 1,686 ms.
- Guarda el catálogo de tiles de forma atómica y conserva el alfa durante las transiciones de color del carrusel.
- Pasaron 24 pruebas automatizadas, las pruebas del lanzador con servicios simulados y classic, widget y quick en VNC. Quedan por verificar EGLFS y los traspasos con el mando Xbox físico.

## v0.0.11.1

### English

- Close the controller descriptor on handoff, retry after disconnect or contention, and ignore controls held through the return.
- Keep a single pending session handoff. Reopen Whale once when the request is missing or invalid.
- Move slow queries off the UI thread, improve application recovery and menu construction, and reduce particle paint CPU time.
- Verified controller regressions, nested XFCE, simulated Cage exits and all three menu variants in VNC. Physical controller handoffs remain pending.

### Español

- Cierra el descriptor del mando al cederlo, reintenta tras desconexión o contención e ignora los controles que siguen pulsados al regresar.
- Mantiene una sola transición pendiente y vuelve a abrir Whale una vez si la solicitud falta o es inválida.
- Separa las consultas lentas del hilo de interfaz, mejora la recuperación de aplicaciones y la construcción de menús, y reduce el coste de pintado de partículas.
- Verificado en VNC con regresiones del mando, XFCE anidado, salidas simuladas de Cage y los tres modos de menú. Queda pendiente el traspaso con el mando físico.

## v0.0.11

### English

- Add optional EGLFS boot on tty3 with manual login or one automatic login per boot. The regular installer preserves the existing boot mode.
- Add a reversible LightDM setup, active-seat permissions for the Telink Rii receiver and a first automatic boot check that follows the supervisor during XFCE and Cage handoffs.
- Check for conflicting XFCE autostart entries and document recovery. Run `bash tools/test-native-login.sh` as a regular user on Debian to test setup and rollback with simulated services.
- Validation covered native login and XFCE return on the NUC prototype, APT simulations and isolated installer tests. A clean installation and real failure recovery with the packaged scripts still need a separate machine or test window.

### Español

- Inicio opcional en EGLFS sobre tty3 con contraseña o acceso automático una vez por arranque. El instalador habitual conserva el modo de inicio.
- Configuración reversible de LightDM, permisos del receptor Telink Rii para la sesión activa y comprobación del supervisor durante el primer inicio automático, incluso al usar XFCE o Cage.
- Detección de conflictos con el inicio automático de XFCE y guía de recuperación. Ejecuta `bash tools/test-native-login.sh` como usuario normal en Debian para probar la instalación y la reversión con servicios simulados.
- Se probaron el inicio nativo y el retorno de XFCE en el prototipo del NUC, la simulación de APT y el instalador aislado. Quedan pendientes una instalación limpia y la recuperación ante un fallo real con los scripts empaquetados.

## v0.0.10

### English

- Add a supervisor for X11 and EGLFS, the optional Moonlight handoff through Cage, and EGLFS startup recovery to X11 or LightDM.
- Add on-demand XFCE with 2× UI scaling on the native X11 session. Show Whale’s return hint and floating menu with Xbox and keyboard navigation. The on-screen keyboard stays open while users select another application field.
- Add **Automatic Mount Volume** shortcuts to XFCE and the installer. In supervised mode the Whale tile opens the configurator in its own full-screen X11 session and restores the Options selection at exit.
- Add manual **X11-Fallback** and **Return to Whale**. If the original graphical mode fails to show a window after the return, reopen X11-Fallback.
- Preserve the previous main branch as `legacy`. The usual X11 launcher remains available. Native supervisor modes are opt-in. The TV regression check for reopening X11-Fallback after a failed return to EGLFS, and a real LightDM recovery check, are pending.

### Español

- Añade un supervisor para X11 y EGLFS, la apertura opcional de Moonlight mediante Cage y la recuperación del arranque EGLFS hacia X11 o LightDM.
- Añade XFCE bajo demanda con escala ×2 en la sesión X11 nativa. Muestra el aviso y el menú flotante de Whale con navegación por mando Xbox y teclado. El teclado en pantalla sigue abierto mientras se cambia de campo en una aplicación.
- Añade accesos a **Volumen de automontaje** en XFCE y en el instalador. En modo supervisado, el tile abre el configurador a pantalla completa en una sesión X11 propia y recupera la selección de Opciones al cerrarlo.
- Añade **X11-Fallback** manual y **Volver a Whale**. Si el modo gráfico original falla al volver, el supervisor abre de nuevo X11-Fallback.
- Conserva la antigua rama principal como `legacy`. El lanzador X11 habitual sigue disponible y los modos nativos del supervisor son opcionales. Queda por probar en TV la reapertura de X11-Fallback tras un retorno fallido a EGLFS y la recuperación real de LightDM.

## v0.0.10-experimental

### English

- Open a temporary XFCE session from **View desktop** and return to the same Whale tile when the session closes.
- Return to Whale with an error notice if the X server or XFCE session fails.
- Verified the normal return and both failure cases in VNC `:2` with Xephyr. The physical EGLFS-to-Xorg transition and Xbox controller validation are pending.

### Español

- Abre una sesión temporal de XFCE desde **Ver escritorio** y vuelve al mismo tile de Whale al cerrar la sesión.
- Vuelve a Whale con un aviso si falla el servidor X o la sesión XFCE.
- Verificado el cierre normal y ambos fallos en VNC `:2` con Xephyr. Queda pendiente probar la transición física de EGLFS a Xorg y el mando Xbox.

## v0.0.5.2

### English

- Keep the Qt Quick carousel behind System Settings and restore it when the panel closes.
- Keep keyboard input in the View + Menu panel until it closes or opens the on-screen keyboard. Support both Xbox D-pad event formats.
- Enlarge the desktop shortcut panel, return hint and Xbox icons on 4K displays.

### Español

- Oculta el carrusel Qt Quick al abrir Ajustes del sistema y lo restaura al cerrar ese panel.
- Mantén el control del teclado en el menú View + Menu hasta cerrarlo o abrir el teclado en pantalla. Admite ambos formatos de eventos de la cruceta Xbox.
- Amplía el menú flotante del escritorio, el aviso de retorno y los iconos Xbox en 4K.

## v0.0.5.1

### English

- Restore keyboard focus to the carousel when moving left from the gear button or closing Options, including with the Qt Quick carousel.
- Scale typography in the gear menu, Options and auxiliary panels to match the main interface on 4K displays.
- Start Options and the floating shortcut menu on their first action and support arrow-key navigation.

### Español

- Devuelve el foco del teclado al carrusel al pulsar izquierda desde el engranaje o al cerrar Opciones, también con el carrusel Qt Quick.
- Escala la tipografía del desplegable del engranaje, Opciones y los paneles auxiliares para que coincida con la interfaz principal en pantallas 4K.
- Selecciona la primera acción al abrir Opciones o el menú flotante del atajo y permite recorrerlos con las flechas.

## v0.0.5

### English

- Whale opens the floating keyboard when you click a supported text field with the controller. This works in Mousepad, XFCE Terminal and Firefox, including kiosk mode. Press Esc to dismiss the keyboard.
- Navigate the automount configurator with the D-pad, edit fields with the on-screen keyboard and confirm actions with A. Exporting with the controller saves a new JSON file in `~/Documents`. Closing the configurator returns you to Options.
- The configurator now opens over a solid background. The View desktop icon matches the size of the other carousel icons.
- The Debian installer now includes AT-SPI. For manual upgrades, install `gir1.2-atspi-2.0` and `at-spi2-core`. If an app does not expose its text fields, use View + Menu or Ctrl + Alt + M to open the keyboard manually.

### Español

- Whale abre el teclado flotante al hacer clic con el mando en un campo de texto compatible. Funciona en Mousepad, XFCE Terminal y Firefox, incluido el modo kiosco. Pulsa Esc para cerrar el teclado.
- Recorre el configurador de automontaje con la cruceta, edita los campos con el teclado en pantalla y confirma con A. Al exportar con el mando se guarda un nuevo archivo JSON en `~/Documents`. Al cerrar el configurador vuelves a Opciones.
- El configurador se abre sobre un fondo opaco. El icono de Ver escritorio tiene el mismo tamaño que los demás iconos del carrusel.
- El instalador de Debian incluye AT-SPI. Si actualizas manualmente, instala `gir1.2-atspi-2.0` y `at-spi2-core`. Si una aplicación no expone sus campos de texto, usa View + Menu o Ctrl + Alt + M para abrir el teclado manualmente.

## v0.0.4

### English

- Add an optional Qt Quick carousel with hardware accelerated rendering. Keep the existing carousel available from Options → Interface.
- Match the new carousel's bottom alignment, transparency, tile icons, selection behavior and accent color to the main interface.
- Create the accent color grid only when opened, reducing the first Options opening delay.
- Include Qt Quick in the Debian installer and package the QML resource. New installations no longer include a Jellyfin tile; it can be added in the tile manager.

### Español

- Añade un carrusel Qt Quick opcional con renderizado acelerado. El carrusel anterior sigue disponible desde Opciones → Interfaz.
- Ajusta la alineación inferior, la transparencia, los iconos, la selección y el color de acento del carrusel nuevo al resto de la interfaz.
- Crea la cuadrícula de colores solo al abrirla para reducir la demora inicial de Opciones.
- Incluye Qt Quick en el instalador de Debian y empaqueta el recurso QML. Las instalaciones nuevas ya no incluyen un tile de Jellyfin; se puede añadir desde el gestor de tiles.

## v0.0.3

### English

- Install Whale on Debian 13 with XFCE/X11 using `bash install.sh`. The installer sets up desktop shortcuts, Blueman, BlueZ, OBEX, Bluetooth audio, Firefox ESR and optional Moonlight. It preserves existing preferences and tiles on updates.
- Register the Xbox connection monitor as a systemd user service and limit the new udev rules to Xbox and Microsoft joystick events on the active seat.
- Enable OpenGL window composition and GPU rendering for both particle backgrounds on supported hardware. Change the setting under Options → Interface and restart Whale. Software rendering remains available.
- Fix first launch without a saved tile catalog. Support Firefox ESR in kiosk mode and allow a custom Jellyfin URL at installation.
- Prepare volume automount without changing fstab during installation. When run through sudo, the configurator uses the invoking user's IDs for filesystems that need them.
- Use the session's authorization policy for power actions and update both installation guides.

### Español

- Instala Whale en Debian 13 con XFCE/X11 mediante `bash install.sh`. El instalador configura accesos directos, Blueman, BlueZ, OBEX, audio Bluetooth, Firefox ESR y Moonlight opcional. Al actualizar conserva los ajustes y los tiles existentes.
- Registra el monitor de conexión Xbox como servicio de usuario de systemd y limita las nuevas reglas udev a los mandos Xbox y Microsoft de la sesión local activa.
- Activa la composición de ventanas con OpenGL y el renderizado por GPU de ambos fondos de partículas en equipos compatibles. El ajuste se cambia en Opciones → Interfaz y se aplica al reiniciar Whale. Se mantiene la alternativa por CPU.
- Corrige el primer arranque sin un catálogo de tiles guardado. Admite Firefox ESR en modo kiosco y permite indicar la URL de Jellyfin durante la instalación.
- Prepara el automontaje sin modificar fstab al instalar. Al aplicar la configuración con sudo, el asistente usa los identificadores del usuario que lo ejecuta cuando el sistema de archivos los requiere.
- Usa los permisos de la sesión para apagar y reiniciar el equipo y actualiza las guías de instalación en ambos idiomas.

## v0.0.2b

### English

- Group themes, accent color and backgrounds under Interface. Add a square color grid, RGB/HEX entry, reset and controller navigation.
- Add configurable image, system wallpaper, live particle and prerendered particle backgrounds. Include an integrated image browser and animated image controls.
- Apply accent colors to controls and icons across the interface. Add a brief gold confirmation flash in background selection and a question mark for About.
- Improve carousel navigation, tile text scrolling, header button animations and menu fades. Stop hidden visual rendering while external applications are open.
- Add an Xbox connection monitor, configurable desktop input and automatic controller switching with rollback attempts.
- Improve the on-screen keyboard, desktop shortcut panel, clipboard pasting in terminals and controller navigation.
- Refine tile management, protected entries, icon alignment, brand icons and system settings navigation.
- Improve Bluetooth dialogs and the volume configurator. Update the bilingual README files and reduce the displayed logo size.

### Español

- Agrupa temas, color de acento y fondos en Interfaz. Añade cuadrícula de colores cuadrados, entrada RGB/HEX, restablecimiento y navegación con mando.
- Añade fondos de imagen, fondo del sistema, partículas y partículas prerenderizadas. Incluye explorador integrado de imágenes y controles animados.
- Aplica el color de acento a controles e iconos de toda la interfaz. Añade un destello dorado al confirmar un fondo y una interrogación en Acerca de.
- Mejora la navegación del carrusel, el desplazamiento de textos, las animaciones de cabecera y los fundidos. Detiene el renderizado oculto al abrir aplicaciones externas.
- Añade un monitor de conexión Xbox, control configurable del escritorio y cambio automático de mando con intento de recuperar el anterior si falla.
- Mejora el teclado en pantalla, el panel de atajos, el pegado en terminales y la navegación con mando.
- Refina la gestión de tiles, las entradas protegidas, la alineación de iconos, los logotipos y la navegación de ajustes del sistema.
- Mejora los diálogos Bluetooth y el configurador de volúmenes. Actualiza los README bilingües y reduce el tamaño visible del logo.

## v0.0.1b

### English

- Initial beta of Whale Media GUI for Debian and XFCE.
- Classic and Carrusel themes, Xbox navigation and configurable tiles.
- Bluetooth tools, on-screen keyboard and desktop shortcuts.
- Independent volume configurator and systemd automount monitor.
- Spanish and English language selector. Some secondary messages still need translation.
- Confirmation before closing Media Center or logging out.
- Documentation in English and Spanish.

### Español

- Primera beta de Whale Media GUI para Debian y XFCE.
- Temas Classic y Carrusel, navegación Xbox y tiles configurables.
- Herramientas Bluetooth, teclado en pantalla y atajos de escritorio.
- Configurador de volúmenes independiente y monitor de automontaje systemd.
- Selector de español e inglés. Quedan mensajes secundarios por traducir.
- Confirmación al cerrar Media Center o cerrar sesión.
- Documentación en inglés y español.
