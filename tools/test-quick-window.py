"""Tests for QuickWindow (M4-A2): focus, overlays, sleep/wake suppression, and handoff."""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QPointF, QSettings, QTimer, Qt
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QMouseEvent

from media_center.config import load_config
from media_center.handoff import (
    ACTIONS_ENV,
    HANDOFF_EXIT_STATUS,
    READY_FD_ENV,
    REQUEST_PATH_ENV,
    RESTART_FOCUS_PATH_ENV,
    RETURN_TILE_ENV,
)
from media_center.services.tile_catalog import TileRevisionConflict
from media_center.ui import accent as accent_mod
from media_center.ui import qml_background as bg_mod
from media_center.ui import qml_overlays as overlays_mod
from media_center.ui import quick_window as qw_mod
from media_center.ui.quick_window import QuickWindow


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _make_ini_settings_factory(ini_path: Path):
    def _factory(*_args, **_kwargs):
        return QSettings(str(ini_path), QSettings.Format.IniFormat)

    return _factory


class QuickWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.app.setApplicationName("Media Center UI")

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmpdir.name)
        self.ini_path = self.tmpdir / "settings.ini"
        self.dpms_calls: list[bool] = []
        self._patches = [
            patch.object(qw_mod, "QSettings", _make_ini_settings_factory(self.ini_path)),
            patch.object(qml_bg := bg_mod, "QSettings", _make_ini_settings_factory(self.ini_path)),
            patch.object(overlays_mod, "QSettings", _make_ini_settings_factory(self.ini_path)),
            patch.object(accent_mod, "QSettings", _make_ini_settings_factory(self.ini_path)),
            patch.object(qw_mod, "set_display_dpms", side_effect=lambda on, **_kw: self.dpms_calls.append(bool(on))),
        ]
        _ = qml_bg
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmpdir.cleanup()

    def _new_window(self, theme: str = "classic") -> QuickWindow:
        settings = QSettings(str(self.ini_path), QSettings.Format.IniFormat)
        settings.setValue("theme", theme)
        settings.sync()
        window = QuickWindow(load_config(None), capture_allowed=False)
        window.resize(1280, 720)
        window.show()
        wait(40)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_navigation_classic_and_carousel(self):
        window = self._new_window("carousel")
        whale = window.whale_controller
        root = window.rootObject()
        count = whale.tiles.count
        self.assertGreaterEqual(count, 2)

        # Carousel: dx>0 on header must NOT move header index; dx<0 exits header.
        window._set_header(0)
        window.move_focus(1, 0)
        self.assertEqual(int(root.property("headerIndex")), 0)
        window.move_focus(-1, 0)
        self.assertEqual(int(root.property("headerIndex")), -1)

        # Carousel: activate_focused while reordering exits reorder without launching.
        window.toggle_reorder()
        self.assertTrue(whale.reordering)
        with patch.object(window, "activate_tile") as act_mock:
            window.activate_focused()
            act_mock.assert_not_called()
        self.assertFalse(whale.reordering)

        # Carousel: clicking non-selected tile only selects it.
        window.select_tile(0)
        with patch.object(window, "activate_tile") as act_mock:
            whale.tileActivated.emit(1)
            act_mock.assert_not_called()
        self.assertEqual(whale.selectedIndex, 1)

        # Classic: header dx>0 advances and wraps from 4 -> tile 0; dy>0 from 4 -> last tile.
        window.apply_theme("classic")
        header = root.findChild(object, "systemHeader")
        self.assertIsNotNone(header)
        header_actions = header.property("actions")
        if hasattr(header_actions, "toVariant"):
            header_actions = header_actions.toVariant()
        self.assertEqual(list(header_actions), ["options", "close", "sleep", "reboot", "poweroff"])

        # When dropdown item 1 is selected, gear button 0 keeps a darker accent distinct from active item 1.
        window._set_header(1)
        wait(220)
        def _find_visual(node, target_name):
            if node.objectName() == target_name:
                return node
            for child in node.childItems():
                found = _find_visual(child, target_name)
                if found is not None:
                    return found
            return None

        gear_slot = _find_visual(header, "headerAction0")
        close_slot = _find_visual(header, "headerAction1")
        gear_btn = _find_visual(header, "headerButton0")
        close_btn = _find_visual(header, "headerButton1")
        self.assertIsNotNone(gear_btn)
        self.assertIsNotNone(close_btn)
        self.assertTrue(bool(gear_slot.property("expandedInactiveGear")))
        self.assertTrue(bool(close_slot.property("active")))
        self.assertNotEqual(gear_btn.property("color"), close_btn.property("color"))

        window._set_header(3)
        window.move_focus(1, 0)
        self.assertEqual(int(root.property("headerIndex")), 4)
        window.move_focus(1, 0)
        self.assertEqual(int(root.property("headerIndex")), -1)
        self.assertEqual(whale.selectedIndex, 0)

        window._set_header(4)
        window.move_focus(0, 1)
        self.assertEqual(int(root.property("headerIndex")), -1)
        self.assertEqual(whale.selectedIndex, whale.tiles.count - 1)

    def test_overlays_open_dispatch_confirm_and_close(self):
        window = self._new_window("classic")
        root = window.rootObject()

        # Options overlay -> logoutRequested opens PowerConfirmationOverlay("logout")
        window.system_action("options")
        wait(60)
        item = window._overlay_item()
        self.assertIsNotNone(item)
        self.assertTrue(bool(root.property("overlayOpen")))
        item.logoutRequested.emit()
        wait(60)
        logout_item = window._overlay_item()
        self.assertIsNotNone(logout_item)
        self.assertEqual(str(logout_item.property("action")), "logout")
        window.go_back()
        wait(60)
        self.assertFalse(bool(root.property("overlayOpen")))

        # Power confirmation overlay (reboot)
        window.system_action("reboot")
        wait(60)
        item = window._overlay_item()
        self.assertIsNotNone(item)
        self.assertEqual(str(item.property("action")), "reboot")
        window.move_focus(1, 0)
        self.assertEqual(int(item.property("selectedIndex")), 1)
        with patch.object(window.service, "system_action") as sys_mock:
            window.activate_focused()
            wait(60)
            sys_mock.assert_called_once_with("reboot")
        self.assertFalse(bool(root.property("overlayOpen")))

        # Bluetooth overlay
        window.system_action("bluetooth")
        wait(60)
        self.assertIsNotNone(window._overlay_item())
        window.go_back()
        wait(60)
        self.assertFalse(bool(root.property("overlayOpen")))

    def test_sleep_and_wake_input_suppression(self):
        window = self._new_window("classic")
        whale = window.whale_controller
        whale.set_selected_index(0)

        window.enter_screen_sleep()
        self.assertTrue(window.sleeping)
        self.assertEqual(self.dpms_calls, [False])

        # Immediate MouseMove (<500 ms) must not wake.
        move_ev = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(10, 10),
            QPointF(10, 10),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QCoreApplication.sendEvent(window, move_ev)
        self.assertTrue(window.sleeping)

        # Wake via KeyPress: wakes without moving/activating, ignores autorepeat until KeyRelease.
        press = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
        QCoreApplication.sendEvent(window, press)
        self.assertFalse(window.sleeping)
        self.assertEqual(self.dpms_calls, [False, True])
        self.assertEqual(whale.selectedIndex, 0)

        repeat = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier, "", True)
        QCoreApplication.sendEvent(window, repeat)
        self.assertEqual(whale.selectedIndex, 0)

        release = QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
        QCoreApplication.sendEvent(window, release)
        self.assertIsNone(window._wake_ignore_key)

        # Wake via controller activity suppresses held direction repeat.
        window.enter_screen_sleep()
        window.controller.direction = (1, 0)
        window.controller.repeat_frames = 0
        window._controller_activity()
        self.assertFalse(window.sleeping)
        wait(20)
        window.controller.repeat_frames = 5
        window.move_focus(1, 0)
        self.assertEqual(whale.selectedIndex, 0)
        window.controller.direction = (0, 0)
        window.controller.repeat_frames = 0
        window.move_focus(1, 0)
        self.assertEqual(whale.selectedIndex, 1)

    def test_handoff_curtain_black_liveness_and_return(self):
        request_file = self.tmpdir / "request.json"
        focus_file = self.tmpdir / "focus.json"
        r_fd, w_fd = os.pipe()
        try:
            env_patch = {
                REQUEST_PATH_ENV: str(request_file),
                ACTIONS_ENV: "xfce,moonlight",
                RESTART_FOCUS_PATH_ENV: str(focus_file),
                RETURN_TILE_ENV: "builtin-1",
                READY_FD_ENV: str(w_fd),
            }
            with patch.dict(os.environ, env_patch, clear=False):
                from media_center.__main__ import report_visible_window

                window = self._new_window("classic")
                report_visible_window(window)
                window.restore_supervised_tile()
                self.assertEqual(window.whale_controller.selectedTileId if hasattr(window.whale_controller, "selectedTileId") else window.whale_controller.tiles.tile_at(window.whale_controller.selectedIndex)["id"], "builtin-1")

                # focus.json overrides RETURN_TILE_ID
                focus_file.write_text(json.dumps({"tile_id": "builtin-2"}), encoding="utf-8")
                window.restart_focus_path = str(focus_file)
                window.restore_supervised_tile()
                self.assertEqual(window.whale_controller.tiles.tile_at(window.whale_controller.selectedIndex)["id"], "builtin-2")
                self.assertFalse(focus_file.exists())

                wait(120)
                os.set_blocking(r_fd, False)
                try:
                    data = os.read(r_fd, 64)
                except BlockingIOError:
                    data = b""
                self.assertTrue(len(data) >= 1, "Expected readiness heartbeat byte")

                # Request handoff writes JSON, releases controller, closes with black curtain and status 42.
                with patch.object(window.controller, "release") as release_mock, patch.object(
                    QCoreApplication, "exit"
                ) as exit_mock:
                    ok = window.request_handoff("xfce", "builtin-2")
                    self.assertTrue(ok)
                    release_mock.assert_called_once()
                    self.assertEqual(window.exit_status, HANDOFF_EXIT_STATUS)
                    payload = json.loads(request_file.read_text(encoding="utf-8"))
                    self.assertEqual(payload["action"], "xfce")
                    self.assertEqual(payload["tile_id"], "builtin-2")
                    wait(1150)
                    image = window.grabWindow()
                    if not image.isNull():
                        self.assertEqual(image.pixelColor(image.width() // 2, image.height() // 2), QColor("#000000"))
                    exit_mock.assert_called()
        finally:
            os.close(r_fd)
            try:
                os.close(w_fd)
            except OSError:
                pass

    def test_no_qtwidgets_in_quick_window_and_main_top_level(self):
        repo_src = Path(__file__).resolve().parents[1] / "src" / "media_center"
        qw_tree = ast.parse((repo_src / "ui" / "quick_window.py").read_text(encoding="utf-8"))
        qw_offenders = []
        for node in ast.walk(qw_tree):
            if isinstance(node, ast.Import):
                qw_offenders.extend(a.name for a in node.names if "QtWidgets" in a.name)
            elif isinstance(node, ast.ImportFrom) and "QtWidgets" in (node.module or ""):
                qw_offenders.append(node.module)
        self.assertEqual(qw_offenders, [])

        main_tree = ast.parse((repo_src / "__main__.py").read_text(encoding="utf-8"))
        main_top_offenders = []
        for node in main_tree.body:
            if isinstance(node, ast.Import):
                main_top_offenders.extend(a.name for a in node.names if "QtWidgets" in a.name)
            elif isinstance(node, ast.ImportFrom) and "QtWidgets" in (node.module or ""):
                main_top_offenders.append(node.module)
        self.assertEqual(main_top_offenders, [])

    def test_runtime_startup_does_not_load_qtwidgets(self):
        import subprocess
        import sys

        repo_src = str(Path(__file__).resolve().parents[1] / "src")
        env = os.environ.copy()
        env["PYTHONPATH"] = repo_src
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["QT_QUICK_BACKEND"] = "software"
        code = (
            "import sys\n"
            "from media_center.__main__ import create_window\n"
            "app, win = create_window(None, 'CPU')\n"
            "loaded = [m for m in ('PySide6.QtWidgets', 'PySide6.QtQuickWidgets') if m in sys.modules]\n"
            "win.exit_status = 0\n"
            "win.close()\n"
            "assert not loaded, f'Unexpected modules loaded: {loaded}'\n"
        )
        res = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_management_and_resync_overlays_integration(self):
        window = self._new_window("classic")
        root = window.rootObject()

        # Tile manager: load, conflict -> save_problem, success -> close overlay
        window._handle_overlay_request("tile_manager")
        wait(80)
        item = window._overlay_item()
        self.assertIsNotNone(item)
        mgr = item.findChild(object, "tileManagerController")
        self.assertIsNotNone(mgr)
        self.assertEqual(len(mgr.property("tiles")), len(window.tile_catalog))

        with patch.object(qw_mod, "save_tile_editor", side_effect=TileRevisionConflict("Conflicto")):
            window._save_managed_tiles(window.tile_catalog)
        self.assertEqual(str(item.property("page")), "save_problem")

        with patch.object(qw_mod, "save_tile_editor", return_value=None):
            window._save_managed_tiles(window.tile_catalog)
        wait(80)
        self.assertFalse(bool(root.property("overlayOpen")))

        # Open options -> emit resyncRequested -> loads ResyncOverlay
        window.system_action("options")
        wait(80)
        options_item = window._overlay_item()
        self.assertIsNotNone(options_item)
        options_item.resyncRequested.emit()
        wait(80)
        resync_item = window._overlay_item()
        self.assertIsNotNone(resync_item)
        self.assertEqual(str(resync_item.property("stage")), "confirm")
        window.go_back()
        wait(80)
        self.assertFalse(bool(root.property("overlayOpen")))

    def test_controller_status_widget_in_main_qml(self):
        window = self._new_window("classic")
        root = window.rootObject()
        widget = root.findChild(object, "controllerStatusWidget")
        label = root.findChild(object, "controllerStatusLabel")
        battery = root.findChild(object, "controllerBatteryIndicator")
        self.assertIsNotNone(widget)
        self.assertIsNotNone(label)
        self.assertIsNotNone(battery)

        # Initially disconnected
        self.assertEqual(str(label.property("text")), "Mando Xbox desconectado")
        self.assertFalse(bool(battery.property("visible")))

        # Connected without known battery
        window._on_controller_connected("Xbox Wireless Controller")
        wait(20)
        self.assertEqual(str(label.property("text")), "Mando Xbox conectado")
        self.assertTrue(bool(battery.property("visible")))
        self.assertEqual(int(battery.property("level")), -1)

        # Battery update
        window._set_controller_battery(72)
        wait(20)
        self.assertEqual(int(battery.property("level")), 72)

        # Disconnected / unavailable
        window._on_controller_unavailable("Se perdió la conexión")
        wait(20)
        self.assertEqual(str(label.property("text")), "Mando Xbox desconectado")
        self.assertFalse(bool(battery.property("visible")))

    def test_volume_configurator_launch(self):
        import sys
        from media_center.handoff import CONTROLLER_POLICY_ENV
        from media_center.volume_launch import VOLUME_ARGS, VOLUME_OPTION_ID

        window = self._new_window("classic")
        window.native_display = False

        # Desktop launch uses ApplicationService with volume module args.
        with patch.dict(os.environ, {ACTIONS_ENV: ""}, clear=False):
            with patch.object(window.service, "launch", return_value=True) as launch_mock, patch.object(
                window, "showMinimized"
            ) as min_mock:
                window._open_volume_configurator()
                launch_mock.assert_called_once()
                argv = launch_mock.call_args.args[0]
                env = launch_mock.call_args.kwargs["env"]
                self.assertEqual(argv, [sys.executable, *VOLUME_ARGS])
                self.assertIn(env[CONTROLLER_POLICY_ENV], ("enabled", "disabled"))
                self.assertTrue(window.external_active)
                min_mock.assert_called_once()
                window.external_active = False

        # Handoff mode delegates to request_handoff("volumes", VOLUME_OPTION_ID).
        with patch.dict(os.environ, {ACTIONS_ENV: "volumes"}, clear=False):
            with patch.object(window, "request_handoff", return_value=True) as handoff_mock:
                window._open_volume_configurator()
                handoff_mock.assert_called_once_with("volumes", VOLUME_OPTION_ID)

        # Native EGLFS display without handoff shows notice instead of crashing.
        window.native_display = True
        with patch.dict(os.environ, {ACTIONS_ENV: ""}, clear=False):
            window._open_volume_configurator()
            self.assertIn("X11", str(window.rootObject().property("notice")))

    def test_options_settings_persist_across_window_instances(self):
        first = self._new_window("classic")
        first.system_action("options")
        wait(60)
        options_item = first._overlay_item()
        self.assertIsNotNone(options_item)
        ctrl = options_item.findChild(object, "optionsController")
        self.assertIsNotNone(ctrl)
        self.assertTrue(bool(ctrl.property("persistSettings")))

        # Persist theme, accent, and controller address.
        ctrl.applyTheme("carousel")
        ctrl.applyAccent("#11AA55")
        first._on_resync_finished(True, "OK", "AA:BB:CC:DD:EE:FF")
        wait(40)
        self.assertEqual(first.whale_controller.activeTheme, "carousel")

        # Verify a brand-new QuickWindow instance reads the persisted values.
        second = QuickWindow(load_config(None), capture_allowed=False)
        second.resize(1280, 720)
        self.addCleanup(second.deleteLater)
        self.addCleanup(second.close)
        self.assertEqual(second.whale_controller.activeTheme, "carousel")
        self.assertEqual(second.settings.value("theme"), "carousel")
        self.assertEqual(str(second.settings.value("accent")).upper(), "#11AA55")
        self.assertEqual(second.settings.value("controller/address"), "AA:BB:CC:DD:EE:FF")

    def test_tile_edits_and_carousel_order_persist_across_instances(self):
        from media_center.services import tile_catalog as tc_mod

        tiles_file = self.tmpdir / "tiles.json"
        order_file = self.tmpdir / "carousel-order.json"
        with patch.object(tc_mod, "tile_catalog_path", return_value=tiles_file), patch.object(
            tc_mod, "carousel_order_path", return_value=order_file
        ), patch.object(qw_mod, "tile_catalog_path", return_value=tiles_file), patch.object(
            qw_mod, "carousel_order_path", return_value=order_file
        ):
            first = self._new_window("carousel")
            original_ids = [t["id"] for t in first.tile_catalog]
            self.assertGreaterEqual(len(original_ids), 2)

            # Live carousel reorder persists to carousel-order.json.
            first.select_tile(0)
            first.toggle_reorder()
            first.move_focus(1, 0)
            first.toggle_reorder()
            self.assertTrue(order_file.exists())
            reordered_ids = [first.tile_catalog[i]["id"] for i in first.whale_controller.tiles.ordered_app_indices()]
            self.assertEqual(reordered_ids[:2], [original_ids[1], original_ids[0]])

            # TileManager save persists renamed tile + order to tiles.json and carousel-order.json.
            edited = [dict(t) for t in first.tile_catalog]
            edited[0]["name"] = "Renamed Test Tile"
            first._tile_edit_revisions = (
                tc_mod.tile_revision(tiles_file),
                tc_mod.tile_revision(order_file),
            )
            first._save_managed_tiles(edited)
            self.assertTrue(tiles_file.exists())

            # Fresh QuickWindow instance sees both edited tile name and persisted order.
            second = QuickWindow(load_config(None), capture_allowed=False)
            second.resize(1280, 720)
            self.addCleanup(second.deleteLater)
            self.addCleanup(second.close)
            loaded_names = {t["id"]: t["name"] for t in second.tile_catalog}
            self.assertEqual(loaded_names[edited[0]["id"]], "Renamed Test Tile")
            loaded_order = [second.tile_catalog[i]["id"] for i in second.whale_controller.tiles.ordered_app_indices()]
            self.assertEqual(loaded_order, [t["id"] for t in edited])

    def test_particle_scale_applied_updates_background_layer(self):
        window = self._new_window("classic")
        bg = window.rootObject().findChild(object, "backgroundLayer")
        self.assertIsNotNone(bg)

        with patch.object(bg, "loadFromSettings", wraps=bg.loadFromSettings) as load_mock:
            window._apply_particle_scale(1.75)
            self.assertAlmostEqual(float(bg.property("particleScale")), 1.75, places=2)
            load_mock.assert_called_once()

    def test_header_date_and_optional_network_identity(self):
        with patch.object(
            qw_mod,
            "network_identity",
            return_value=("media-srv - user", "192.168.0.13  ·  Ethernet (enp1s0)"),
        ):
            window = self._new_window("classic")
            root = window.rootObject()

            # Header clock shows both time and formatted date separated by "·".
            header = root.findChild(object, "systemHeader")
            self.assertIsNotNone(header)
            clock = header.findChild(object, "headerClock")
            self.assertIsNotNone(clock)
            self.assertIn("·", str(clock.property("text")))

            # Host/IP widget hidden by default.
            identity_widget = root.findChild(object, "networkIdentityWidget")
            host_label = root.findChild(object, "hostIdentityLabel")
            net_label = root.findChild(object, "networkAddressLabel")
            self.assertIsNotNone(identity_widget)
            self.assertFalse(bool(identity_widget.property("visible")))

            # Toggle on via OptionsController -> visible, populated, and persisted.
            window.system_action("options")
            wait(60)
            ctrl = window._overlay_item().findChild(object, "optionsController")
            self.assertIsNotNone(ctrl)
            ctrl.setShowNetworkIdentity(True)
            wait(80)
            self.assertTrue(bool(identity_widget.property("visible")))
            self.assertEqual(str(host_label.property("text")), "media-srv - user")
            self.assertEqual(str(net_label.property("text")), "192.168.0.13  ·  Ethernet (enp1s0)")

            second = QuickWindow(load_config(None), capture_allowed=False)
            second.resize(1280, 720)
            self.addCleanup(second.deleteLater)
            self.addCleanup(second.close)
            self.assertTrue(second.whale_controller.showNetworkIdentity)

    def test_options_overlay_active_fill_matches_whale_controller(self):
        window = self._new_window("classic")
        window.system_action("options")
        wait(60)
        item = window._overlay_item()
        self.assertIsNotNone(item)
        self.assertEqual(QColor(item.property("activeFillColor")), window.whale_controller.activeFillColor)
        window.whale_controller.refresh_theme_colors("#f28fc5")
        wait(20)
        self.assertEqual(QColor(item.property("activeFillColor")), window.whale_controller.activeFillColor)

    def test_options_text_field_opens_keyboard_with_xbox_controller(self):
        window = self._new_window("classic")
        window._on_controller_connected("Xbox Wireless Controller")
        window.system_action("options")
        wait(60)
        item = window._overlay_item()
        self.assertIsNotNone(item)
        kb = item.findChild(object, "optionsInlineKeyboard")
        self.assertIsNotNone(kb)

        # Accent -> HEX block -> A opens on-screen keyboard
        item.openPage("accent")
        item.setProperty("colorBlock", 2)
        item.activateFocused()
        self.assertEqual(str(item.property("textKeyboardField")), "hex")
        self.assertTrue(bool(kb.property("visible")))
        kb.accepted.emit("#112233")
        wait(20)
        self.assertEqual(str(item.property("textKeyboardField")), "")
        self.assertFalse(bool(kb.property("visible")))
        self.assertEqual(str(item.property("draftHex")).upper(), "#112233")

        # Accent -> RGB block -> enter -> A opens on-screen keyboard for R channel
        item.setProperty("colorBlock", 1)
        item.setProperty("colorEditing", False)
        item.setProperty("rgbIndex", 0)
        item.activateFocused()  # enter RGB editing without stealing focus
        self.assertTrue(bool(item.property("colorEditing")))
        self.assertEqual(str(item.property("textKeyboardField")), "")
        item.activateFocused()  # open keyboard for R
        self.assertEqual(str(item.property("textKeyboardField")), "r")
        self.assertTrue(bool(kb.property("visible")))
        kb.accepted.emit("200")
        wait(20)
        self.assertEqual(str(item.property("textKeyboardField")), "")
        self.assertEqual(str(item.property("draftR")), "200")


if __name__ == "__main__":
    unittest.main()
