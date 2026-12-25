"""Native Qt Quick host for the home views and system overlays."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import shutil

from PySide6.QtCore import QCoreApplication, QElapsedTimer, QEvent, QSettings, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtQuick import QQuickView

from ..handoff import (
    ACTIONS_ENV, AUTO_ROLLBACK_NOTICE_ENV, DRM_HOTPLUG_RESTART_STATUS, HANDOFF_EXIT_STATUS, MOONLIGHT_COMMAND,
    REQUEST_PATH_ENV, RESTART_EXIT_STATUS, RESTART_FOCUS_PATH_ENV, RETURN_ERROR_ENV,
    RETURN_TILE_ENV, UPDATE_RESTART_STATUS, X11_FAILSAFE_ENV, X11_RECOVERY_ENV,
)
from ..input.controller import Controller
from ..services.applications import ApplicationService
from ..services.display_sleep import normalize_screen_sleep_minutes, set_display_dpms
from ..services.identity import network_identity, xbox_battery
from ..services.kiosk import extract_kiosk_url, is_firefox_web_command, wpe_kiosk_launch
from ..services.query import BackgroundQuery
from ..services.updater import confirm_boot_ok
from ..services.tile_catalog import (
    TileRevisionConflict, _save_json, carousel_order_path, load_tile_catalog,
    parse_carousel_order, save_carousel_order, save_tile_editor,
    tile_catalog_path, tile_revision,
)
from .qml_background import register_background_qml_types
from .qml_bridge import QML_DIR, TileIconProvider, WhaleController
from .responsive import compute_scale, load_layout_config


class QuickWindow(QQuickView):
    overlayRequested = Signal(str)

    def __init__(self, config, *, capture_allowed=None):
        register_background_qml_types()
        super().__init__()
        self.config = config
        self.settings = QSettings("MediaCenter", "MediaCenterUI")
        self.layout_config = load_layout_config()
        self.tile_catalog = load_tile_catalog(config)
        self.whale_controller = WhaleController(self)
        self.apply_theme(self.settings.value("theme", "classic"))
        self.engine().addImageProvider("tileicons", TileIconProvider(lambda: self.tile_catalog))
        self.rootContext().setContextProperty("whale", self.whale_controller)
        self.rootContext().setContextProperty("tileModel", self.whale_controller.tiles)
        self.rootContext().setContextProperty("shell", self)
        self.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.setSource(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
        if self.status() != QQuickView.Status.Ready:
            raise RuntimeError("\n".join(error.toString() for error in self.errors()))
        self.setTitle("Media Center")
        self.widthChanged.connect(self._rescale)
        self.heightChanged.connect(self._rescale)
        self._rescale()
        self.notice_timer = QTimer(self, singleShot=True)
        self.notice_timer.timeout.connect(lambda: self.rootObject().setProperty("notice", ""))
        self.native_display = QGuiApplication.platformName() == "eglfs"
        self.restart_focus_path = os.environ.pop(RESTART_FOCUS_PATH_ENV, None)
        self.exit_status = None
        self.sleeping = False
        self.consume_controller_wake = False
        self._wake_ignore_key = None
        self._sleep_elapsed = QElapsedTimer()
        self._wake_controller_direction = (0, 0)
        self._overlay_generation = 0
        self._overlay_closing = False
        self._pending_overlay_props = None
        self._tile_edit_revisions = None
        self._resync_runner = None
        self.external_active = False
        self.service = ApplicationService(config, self)
        self.service.failed.connect(self.show_runtime_notice)
        self.service.returned.connect(self._return_from_application)
        self.controller = Controller(self, capture_allowed=capture_allowed)
        self.controller.move.connect(self.move_focus)
        self.controller.activate.connect(self.activate_focused)
        self.controller.back.connect(self.go_back)
        self.controller.reorder.connect(self.toggle_reorder)
        self.controller.activity.connect(self._controller_activity)
        self.controller.shortcut_requested.connect(self.go_back)
        self.controller.connected.connect(self._on_controller_connected)
        self.controller.unavailable.connect(self._on_controller_unavailable)
        self.controller_connected = False
        self.controller_name = ""
        self.controller_battery: int | None = None
        self._battery_query = BackgroundQuery(self)
        self._battery_query.ready.connect(self._set_controller_battery)
        self._battery_timer = QTimer(self)
        self._battery_timer.setInterval(30000)
        self._battery_timer.timeout.connect(self._poll_controller_battery)
        self._battery_timer.start()
        self._show_network_identity = False
        self._identity_query = BackgroundQuery(self)
        self._identity_query.ready.connect(self._set_network_identity)
        self._identity_timer = QTimer(self)
        self._identity_timer.setInterval(30000)
        self._identity_timer.timeout.connect(self._poll_network_identity)
        self._apply_network_identity_visibility(self.settings.value("ui/show_network_identity", False, type=bool))
        self.whale_controller.moveRequested.connect(self.move_focus)
        self.whale_controller.tileActivated.connect(self._on_tile_activated)
        self.whale_controller.tileSelected.connect(self.select_tile)
        self.whale_controller.reorderToggled.connect(self.toggle_reorder)
        self.overlayRequested.connect(self._handle_overlay_request)
        overlay_loader = self.rootObject().findChild(object, "overlayLoader")
        if overlay_loader is not None:
            overlay_loader.loaded.connect(self._bind_overlay_item)
        bg = self.rootObject().findChild(object, "backgroundLayer")
        if bg is not None and hasattr(bg, "loadFromSettings"):
            bg.loadFromSettings()
        self.rootObject().systemAction.connect(self.system_action)
        self.rootObject().curtainBlack.connect(self._present_black)
        self.activeChanged.connect(self._sync_capture)
        QGuiApplication.instance().aboutToQuit.connect(self.controller.close)
        self.sleep_timer = QTimer(self, singleShot=True)
        self.sleep_timer.timeout.connect(self.enter_screen_sleep)
        self.apply_screen_sleep_timeout(self.settings.value("screen/sleep_minutes", 0))

    def apply_theme(self, theme):
        whale = self.whale_controller
        selected = whale.tiles.tile_at(whale.selectedIndex)
        self.order_revision = tile_revision(carousel_order_path())
        order = parse_carousel_order(self.tile_catalog, self.order_revision) if theme == "carousel" else None
        whale.set_active_theme("carousel" if theme == "carousel" else "classic")
        whale.set_tiles(self.tile_catalog, order)
        whale.set_reordering(False)
        if selected:
            whale.set_selected_index(whale.tiles.row_for_tile_id(selected["id"]))

    def _rescale(self):
        if self.width() and self.height():
            self.whale_controller.set_scale_factor(compute_scale(self.width(), self.height(), self.layout_config))

    def show_runtime_notice(self, message, duration=5000):
        self.rootObject().setProperty("notice", message)
        self.notice_timer.start(duration)

    def _sync_capture(self):
        if self.isActive() and self.exit_status is None and not self.external_active:
            self.controller.acquire()
            self._reset_sleep_timer()
        else:
            self.controller.release()
            self.sleep_timer.stop()

    def _set_header(self, index):
        self.rootObject().setProperty("headerIndex", index)
        self.whale_controller.set_tiles_focused(index < 0)

    def select_tile(self, index):
        self._set_header(-1)
        self.whale_controller.set_selected_index(index)

    def _overlay_item(self):
        loader = self.rootObject().findChild(object, "overlayLoader")
        return loader.property("item") if loader is not None else None

    def _overlay_key(self, key):
        if not self.rootObject().property("overlayOpen"):
            return False
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            QCoreApplication.sendEvent(self, QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier))
        return True

    def _on_tile_activated(self, index):
        whale = self.whale_controller
        if whale.activeTheme == "carousel" and index != whale.selectedIndex:
            self.select_tile(index)
            return
        self.activate_tile(index)

    def move_focus(self, dx, dy):
        if self.exit_status is not None or self.consume_controller_wake or self._overlay_closing or not (dx or dy):
            return
        if self._wake_controller_direction != (0, 0):
            if self.controller.direction == self._wake_controller_direction and self.controller.repeat_frames > 0:
                return
            if self.controller.direction != self._wake_controller_direction:
                self._wake_controller_direction = (0, 0)
        item = self._overlay_item()
        if item is not None:
            if hasattr(item, "moveFocus"):
                item.moveFocus(dx, dy)
            else:
                key = (Qt.Key.Key_Right if dx > 0 else Qt.Key.Key_Left) if dx else (
                    Qt.Key.Key_Down if dy > 0 else Qt.Key.Key_Up)
                self._overlay_key(key)
            return
        whale = self.whale_controller
        header = self.rootObject().property("headerIndex")
        count = whale.tiles.count
        if header >= 0:
            if whale.activeTheme == "carousel":
                if dx < 0:
                    self._set_header(-1)
                elif dx > 0:
                    return
                elif dy > 0 and header == 4:
                    self._set_header(-1)
                elif dy:
                    self._set_header(max(0, min(4, header + dy)))
            else:
                if dx < 0:
                    self._set_header(-1)
                elif dx > 0:
                    if header == 4:
                        self.select_tile(0)
                    else:
                        self._set_header(header + 1)
                elif dy > 0:
                    if header == 4:
                        if count:
                            self.select_tile(count - 1)
                    else:
                        self._set_header(header + 1)
                elif dy < 0:
                    self._set_header(max(0, header - 1))
            return
        if dy:
            if dy < 0 or whale.activeTheme == "classic":
                self._set_header(0)
            return
        old = whale.selectedIndex
        target = old + dx
        if not 0 <= target < count:
            if whale.activeTheme == "classic":
                self._set_header(0 if dx > 0 else 4)
        elif whale.reordering and whale.move_tile(old, target):
            try:
                ids = [self.tile_catalog[i]["id"] for i in whale.tiles.ordered_app_indices()]
                self.order_revision = save_carousel_order(ids, self.order_revision)
            except OSError as error:
                whale.move_tile(target, old)
                self.show_runtime_notice(f"No se pudo guardar el orden: {error}")
        else:
            self.select_tile(target)

    def toggle_reorder(self):
        whale = self.whale_controller
        if (not self.consume_controller_wake and not self._overlay_closing and self.exit_status is None
                and whale.tilesFocused and whale.activeTheme == "carousel"
                and not self.rootObject().property("overlayOpen")):
            whale.set_reordering(not whale.reordering)

    def activate_focused(self):
        if self.consume_controller_wake or self._overlay_closing or self.exit_status is not None:
            return
        item = self._overlay_item()
        if item is not None:
            if hasattr(item, "activateFocused"):
                item.activateFocused()
            else:
                self._overlay_key(Qt.Key.Key_Return)
            return
        index = self.rootObject().property("headerIndex")
        if index < 0:
            if self.whale_controller.reordering:
                self.whale_controller.set_reordering(False)
                return
            self.activate_tile(self.whale_controller.selectedIndex)
        else:
            self.system_action(("options", "close", "sleep", "reboot", "poweroff")[index])

    def activate_tile(self, index):
        if self.exit_status is not None or self.external_active:
            return
        item = self.whale_controller.tiles.tile_at(index)
        if not item:
            return
        self.select_tile(index)
        kind, value = item["type"], item["value"]
        if kind == "builtin":
            if value == "desktop":
                if not self.request_handoff("xfce", item["id"]):
                    if self.native_display:
                        self.show_runtime_notice("Esta opción requiere iniciar Whale en X11.")
                    else:
                        self.showMinimized()
            else:
                self.system_action(value)
            return
        try:
            argv = shlex.split(value) if kind == "command" else [value]
        except ValueError as error:
            self.show_runtime_notice(f"Comando no válido: {error}")
            return
        env = None
        if item.get("kiosk") or is_firefox_web_command(argv):
            url = extract_kiosk_url(argv)
            if not url:
                self.show_runtime_notice("El kiosco web necesita una URL en el comando del tile.")
                return
            details = dict(url=url, title=item["name"], accent=self.config["ui"]["accent"])
            if self.native_display and self.request_handoff("web", item["id"], details):
                return
            if not self.native_display:
                argv, env = wpe_kiosk_launch(**details, use_labwc=bool(shutil.which("labwc")),
                    nested=True, scale=self.whale_controller.scaleFactor,
                    overlay_controls=self.settings.value("kiosk/overlay_controls", True, type=bool),
                    keyboard_close_on_accept=self.settings.value("keyboard/close_on_accept", False, type=bool))
        elif self.native_display and tuple(argv) == MOONLIGHT_COMMAND and self.request_handoff("moonlight", item["id"]):
            return
        if self.native_display:
            self.show_runtime_notice("Esta opción requiere iniciar Whale en X11.")
            return
        if self.service.launch(argv, wait=True, env=env):
            self.external_active = True
            self._sync_capture()
            self.whale_controller.set_suspended(True)
            self.showMinimized()

    def _return_from_application(self):
        self.external_active = False
        self.whale_controller.set_suspended(False)
        if self.config["ui"].get("fullscreen", True):
            self.showFullScreen()
        else:
            self.showNormal()
        self.requestActivate()
        self._sync_capture()

    @Slot(str)
    def system_action(self, action):
        if self.exit_status is not None:
            return
        if action == "sleep":
            self.enter_screen_sleep()
        elif action == "logout" and self.native_display:
            self.show_runtime_notice("Usa Cerrar para salir de Whale en EGLFS.")
        else:
            self.overlayRequested.emit(action)

    @Slot(str)
    def _handle_overlay_request(self, action):
        from .qml_bridge import (
            BLUETOOTH_OVERLAY_QML_PATH,
            POWER_CONFIRMATION_OVERLAY_QML_PATH,
            RESYNC_OVERLAY_QML_PATH,
            THEME_OPTIONS_OVERLAY_QML_PATH,
            TILE_MANAGER_OVERLAY_QML_PATH,
        )
        from .qml_overlays import register_overlay_qml_types

        register_overlay_qml_types()
        if action == "options":
            self.open_overlay(QUrl.fromLocalFile(str(THEME_OPTIONS_OVERLAY_QML_PATH)))
        elif action in ("close", "logout", "reboot", "poweroff"):
            self.open_overlay(
                QUrl.fromLocalFile(str(POWER_CONFIRMATION_OVERLAY_QML_PATH)),
                props={"action": action},
            )
        elif action == "bluetooth":
            self.open_overlay(QUrl.fromLocalFile(str(BLUETOOTH_OVERLAY_QML_PATH)))
        elif action == "resync":
            self.open_overlay(QUrl.fromLocalFile(str(RESYNC_OVERLAY_QML_PATH)))
        elif action == "tile_manager":
            self._tile_edit_revisions = (
                tile_revision(tile_catalog_path()),
                tile_revision(carousel_order_path()),
            )
            self.open_overlay(QUrl.fromLocalFile(str(TILE_MANAGER_OVERLAY_QML_PATH)))

    def _bind_overlay_item(self):
        item = self._overlay_item()
        if item is None:
            return
        props = self._pending_overlay_props
        self._pending_overlay_props = None
        if props:
            for key, value in props.items():
                item.setProperty(key, value)
        options_ctrl = item.findChild(object, "optionsController")
        if options_ctrl is not None and hasattr(options_ctrl, "persistSettings"):
            options_ctrl.setProperty("persistSettings", True)
            if hasattr(options_ctrl, "loadFromSettings"):
                options_ctrl.loadFromSettings()
        if options_ctrl is not None and hasattr(options_ctrl, "particleScaleApplied"):
            options_ctrl.particleScaleApplied.connect(self._apply_particle_scale)
        if options_ctrl is not None and hasattr(options_ctrl, "networkIdentityToggled"):
            options_ctrl.networkIdentityToggled.connect(self._apply_network_identity_visibility)
        if options_ctrl is not None and hasattr(options_ctrl, "updateRestartRequested"):
            options_ctrl.updateRestartRequested.connect(lambda: self.restart_interface(RESTART_EXIT_STATUS))
        elif hasattr(item, "updateRestartRequested"):
            item.updateRestartRequested.connect(lambda: self.restart_interface(RESTART_EXIT_STATUS))
        if hasattr(item, "confirmed"):
            item.confirmed.connect(self.perform_confirmed_action)
        for sig_name in ("closed", "cancelled", "finished"):
            if hasattr(item, sig_name):
                getattr(item, sig_name).connect(lambda *_args: self.close_overlay())
        if hasattr(item, "themeApplied"):
            item.themeApplied.connect(self.apply_theme)
        if hasattr(item, "languageApplied"):
            item.languageApplied.connect(lambda _lang: self.restart_interface())
        if hasattr(item, "accentApplied"):
            item.accentApplied.connect(self.whale_controller.refresh_theme_colors)
        if hasattr(item, "backgroundApplied"):
            bg = self.rootObject().findChild(object, "backgroundLayer")
            if bg is not None and hasattr(bg, "apply"):
                item.backgroundApplied.connect(bg.apply)
        if hasattr(item, "resyncRequested"):
            if hasattr(item, "showProgress"):
                item.resyncRequested.connect(self.start_controller_resync)
            else:
                item.resyncRequested.connect(lambda: self._handle_overlay_request("resync"))
        if hasattr(item, "volumeConfigRequested"):
            item.volumeConfigRequested.connect(self._open_volume_configurator)
        if hasattr(item, "failsafeToggled"):
            item.failsafeToggled.connect(self._toggle_x11_failsafe)
        if hasattr(item, "logoutRequested"):
            item.logoutRequested.connect(lambda: self.system_action("logout"))
        if hasattr(item, "loadTiles") and hasattr(item, "saveRequested"):
            item.loadTiles(self.tile_catalog)
            item.saveRequested.connect(self._save_managed_tiles)
            if hasattr(item, "reloadRequested"):
                item.reloadRequested.connect(self._reload_managed_tiles)
        if hasattr(item, "openSession"):
            item.openSession()

    def start_controller_resync(self):
        from ..input.resync import ControllerResync

        item = self._overlay_item()
        if self._resync_runner is None:
            self._resync_runner = ControllerResync(self)
            self._resync_runner.progress.connect(self._on_resync_progress)
            self._resync_runner.finished.connect(self._on_resync_finished)
        if hasattr(self.controller, "suspend_for_resync"):
            self.controller.suspend_for_resync()
        if item is not None and hasattr(item, "showProgress"):
            item.showProgress("Comprobando el dispositivo Bluetooth…")
        address = self.settings.value("controller/address", "")
        self._resync_runner.start(str(address or ""))

    def _apply_particle_scale(self, scale: float):
        bg = self.rootObject().findChild(object, "backgroundLayer")
        if bg is None:
            return
        if hasattr(bg, "loadFromSettings"):
            bg.loadFromSettings()
        bg.setProperty("particleScale", float(scale))

    def _on_resync_progress(self, message):
        item = self._overlay_item()
        if item is not None and hasattr(item, "showProgress"):
            item.showProgress(message)

    def _on_resync_finished(self, success, message, new_address=""):
        if success and new_address:
            self.settings.setValue("controller/address", new_address)
            self.settings.sync()
        if hasattr(self.controller, "resume_after_resync"):
            self.controller.resume_after_resync()
        item = self._overlay_item()
        if item is not None and hasattr(item, "showComplete"):
            item.showComplete(bool(success), message)

    def _on_controller_connected(self, name: str):
        self.controller_connected = True
        self.controller_name = str(name or "")
        self.controller_battery = None
        self.whale_controller.set_controller_status(True, None, self.controller_name)
        self._battery_query.request(xbox_battery, replace=True)

    def _on_controller_unavailable(self, _reason: str = ""):
        self.controller_connected = False
        self.controller_name = ""
        self.controller_battery = None
        self.whale_controller.set_controller_status(False, None, "")

    def _poll_controller_battery(self):
        if self.controller_connected:
            self._battery_query.request(xbox_battery)

    def _set_controller_battery(self, level):
        if self.controller_connected:
            self.controller_battery = None if level is None else int(level)
            self.whale_controller.set_controller_status(
                True, self.controller_battery, self.controller_name
            )

    def _apply_network_identity_visibility(self, visible: bool):
        self._show_network_identity = bool(visible)
        self.whale_controller.set_network_identity(self._show_network_identity)
        if self._show_network_identity and not self.sleeping and self.exit_status is None:
            self._identity_query.request(network_identity, replace=True)
            if not self._identity_timer.isActive():
                self._identity_timer.start()
        else:
            self._identity_timer.stop()

    def _poll_network_identity(self):
        if self._show_network_identity and not self.sleeping and self.exit_status is None:
            self._identity_query.request(network_identity)

    def _set_network_identity(self, result):
        if self._show_network_identity and isinstance(result, tuple) and len(result) >= 2:
            self.whale_controller.set_network_identity(True, result[0], result[1])

    def _open_volume_configurator(self):
        try:
            from ..volume_launch import launch_volume_configurator

            launch_volume_configurator(self)
        except Exception as error:
            self.show_runtime_notice(f"No se pudo abrir el configurador de volumen: {error}")

    def _toggle_x11_failsafe(self):
        if os.environ.get(X11_FAILSAFE_ENV) == "1":
            os.environ.pop(X11_FAILSAFE_ENV, None)
        else:
            os.environ[X11_FAILSAFE_ENV] = "1"
        self.restart_interface()

    def _save_managed_tiles(self, items):
        revisions = self._tile_edit_revisions or (
            tile_revision(tile_catalog_path()),
            tile_revision(carousel_order_path()),
        )
        try:
            save_tile_editor(list(items), revisions)
        except TileRevisionConflict as error:
            item = self._overlay_item()
            if item is not None and hasattr(item, "showSaveProblem"):
                item.showSaveProblem("Conflicto al guardar", str(error), True)
            else:
                self.show_runtime_notice(str(error))
            return
        except OSError as error:
            item = self._overlay_item()
            if item is not None and hasattr(item, "showSaveProblem"):
                item.showSaveProblem("No se pudo guardar", str(error), False)
            else:
                self.show_runtime_notice(str(error))
            return
        self.tile_catalog = load_tile_catalog(self.config)
        self.apply_theme(self.whale_controller.activeTheme)
        self.close_overlay()

    def _reload_managed_tiles(self):
        self.tile_catalog = load_tile_catalog(self.config)
        self._tile_edit_revisions = (
            tile_revision(tile_catalog_path()),
            tile_revision(carousel_order_path()),
        )
        item = self._overlay_item()
        if item is not None and hasattr(item, "loadTiles"):
            item.loadTiles(self.tile_catalog)

    @Slot(QUrl)
    def open_overlay(self, source, *, props=None):
        self._overlay_generation += 1
        generation = self._overlay_generation
        self._overlay_closing = True
        self._pending_overlay_props = dict(props) if props else None

        def _apply():
            if generation != self._overlay_generation:
                return
            self.rootObject().setProperty("overlaySource", source)
            self._overlay_closing = False

        QTimer.singleShot(0, self, _apply)

    @Slot()
    def close_overlay(self):
        self.open_overlay(QUrl())

    def go_back(self):
        if self.exit_status is not None or self.consume_controller_wake or self._overlay_closing:
            return
        item = self._overlay_item()
        if item is not None:
            if hasattr(item, "goBack"):
                item.goBack()
            else:
                self._overlay_key(Qt.Key.Key_Escape)
            return
        if self.whale_controller.reordering:
            self.toggle_reorder()
        elif not self.whale_controller.tilesFocused:
            self._set_header(-1)
        else:
            self.system_action("close")

    def keyPressEvent(self, event):
        if self._overlay_closing:
            return
        if self.rootObject().property("overlayOpen"):
            return super().keyPressEvent(event)
        key = event.key()
        directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                      Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if key in directions:
            self.move_focus(*directions[key])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate_focused()
        elif key == Qt.Key.Key_E:
            self.toggle_reorder()
        elif key == Qt.Key.Key_Escape:
            self.go_back()
        elif key == Qt.Key.Key_F11 and not self.native_display:
            self.showNormal() if self.visibility() == self.Visibility.FullScreen else self.showFullScreen()
        else:
            super().keyPressEvent(event)

    def event(self, event):
        etype = event.type()
        wake_key = getattr(self, "_wake_ignore_key", None)
        if wake_key is not None:
            if etype == QEvent.Type.KeyPress and event.key() == wake_key:
                return True
            if etype == QEvent.Type.KeyRelease and event.key() == wake_key:
                self._wake_ignore_key = None
                return True
        if etype in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.KeyPress,
                     QEvent.Type.TouchBegin, QEvent.Type.Wheel) and hasattr(self, "sleep_timer"):
            if self.exit_status is not None:
                return True
            if self.sleeping:
                if etype == QEvent.Type.MouseMove and self._sleep_elapsed.isValid() and self._sleep_elapsed.elapsed() < 500:
                    return True
                if etype == QEvent.Type.KeyPress:
                    self._wake_ignore_key = event.key()
                self.wake_screen_sleep()
                return True
            self._reset_sleep_timer()
        return super().event(event)

    def _controller_activity(self):
        if self.sleeping:
            self._wake_controller_direction = self.controller.direction
            self.consume_controller_wake = True
            self.wake_screen_sleep()
            QTimer.singleShot(0, self, lambda: setattr(self, "consume_controller_wake", False))
        else:
            self._reset_sleep_timer()

    @Slot(int)
    def apply_screen_sleep_timeout(self, minutes):
        self.sleep_minutes = normalize_screen_sleep_minutes(minutes)
        self._reset_sleep_timer()

    def _reset_sleep_timer(self):
        if self.sleep_minutes and self.isActive() and not self.sleeping and self.exit_status is None and not self.external_active:
            self.sleep_timer.start(self.sleep_minutes * 60000)
        else:
            self.sleep_timer.stop()

    def enter_screen_sleep(self):
        if self.sleeping or self.exit_status is not None:
            return
        self.sleeping = True
        self._sleep_elapsed.start()
        self.sleep_timer.stop()
        self._battery_timer.stop()
        self._identity_timer.stop()
        self.whale_controller.set_suspended(True)
        self.rootObject().setProperty("sleeping", True)
        set_display_dpms(False, native_display=self.native_display)

    def wake_screen_sleep(self):
        if not self.sleeping:
            return
        if self.native_display and self.restart_focus_path and self.settings.value("screen/drm_wake_reset", True, type=bool):
            self.restart_interface(DRM_HOTPLUG_RESTART_STATUS)
            return
        set_display_dpms(True, native_display=self.native_display)
        self.sleeping = False
        self.rootObject().setProperty("sleeping", False)
        self.whale_controller.set_suspended(False)
        self._battery_timer.start()
        if self._show_network_identity:
            self._identity_timer.start()
            self._identity_query.request(network_identity, replace=True)
        self._reset_sleep_timer()

    def request_handoff(self, action, tile_id, extra=None):
        dest = os.environ.get(REQUEST_PATH_ENV)
        if not dest or action not in os.environ.get(ACTIONS_ENV, "").split(","):
            return False
        if self.exit_status is None:
            try:
                _save_json(Path(dest), {"action": action, "tile_id": tile_id, **(extra or {})})
            except OSError as error:
                self.show_runtime_notice(f"No se pudo cambiar de sesión: {error}")
            else:
                self._finish_with_curtain(HANDOFF_EXIT_STATUS)
        return True

    def restart_interface(self, exit_status=RESTART_EXIT_STATUS):
        if self.exit_status is not None:
            return
        item = self.whale_controller.tiles.tile_at(self.whale_controller.selectedIndex)
        if self.restart_focus_path and item:
            try:
                _save_json(Path(self.restart_focus_path), {"tile_id": item["id"]})
            except OSError as error:
                import logging
                logging.getLogger(__name__).warning("Could not save focus: %s", error)
        self._finish_with_curtain(exit_status)

    def restore_supervised_tile(self):
        tile_id = os.environ.get(RETURN_TILE_ENV)
        if self.restart_focus_path:
            path = Path(self.restart_focus_path)
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                path.unlink()
                if isinstance(saved, dict):
                    tile_id = saved.get("tile_id", tile_id)
            except FileNotFoundError:
                pass
            except (OSError, ValueError) as error:
                self.show_runtime_notice(str(error))
        index = self.whale_controller.tiles.row_for_tile_id(tile_id)
        if index >= 0:
            self.select_tile(index)
        confirm_boot_ok()
        rollback_notice = os.environ.pop(AUTO_ROLLBACK_NOTICE_ENV, None)
        if rollback_notice:
            self.show_runtime_notice(rollback_notice, 8000)
        elif os.environ.get(X11_RECOVERY_ENV) == "1":
            self.show_runtime_notice("EGLFS no pudo iniciar. Whale está en modo X11.", 8000)
        elif os.environ.get(RETURN_ERROR_ENV):
            self.show_runtime_notice("No se pudo completar el cambio de sesión.", 8000)

    def _finish_with_curtain(self, status):
        if self.exit_status is not None:
            return
        self.settings.sync()
        self.exit_status = status
        self.controller.release()
        self.sleep_timer.stop()
        self._battery_timer.stop()
        self._identity_timer.stop()
        self.whale_controller.set_suspended(True)
        self.rootObject().setProperty("closing", True)
        if not self.isExposed() or self.sleeping:
            QTimer.singleShot(0, self, self._exit)
        else:
            # A lost output may stop the scene graph mid-fade.
            QTimer.singleShot(1000, self, self._exit)

    def _present_black(self):
        self.update()
        QGuiApplication.sync()
        QTimer.singleShot(50, self, self._exit)

    def _exit(self):
        QCoreApplication.exit(self.exit_status)

    def closeEvent(self, event):
        if self.exit_status is None:
            event.ignore()
            self.system_action("close")
        else:
            super().closeEvent(event)

    @Slot(str)
    def perform_confirmed_action(self, action):
        self.close_overlay()
        if action == "close":
            self._finish_with_curtain(0)
        elif action == "logout" and not self.native_display:
            self.service.launch(["xfce4-session-logout", "--logout", "--fast"])
        elif action in ("reboot", "poweroff"):
            self.service.system_action(action)
