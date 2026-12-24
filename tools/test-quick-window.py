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

        # Classic: header dx>0 advances and wraps from 5 -> tile 0; dy>0 from 5 -> last tile.
        window.apply_theme("classic")
        window._set_header(4)
        window.move_focus(1, 0)
        self.assertEqual(int(root.property("headerIndex")), 5)
        window.move_focus(1, 0)
        self.assertEqual(int(root.property("headerIndex")), -1)
        self.assertEqual(whale.selectedIndex, 0)

        window._set_header(5)
        window.move_focus(0, 1)
        self.assertEqual(int(root.property("headerIndex")), -1)
        self.assertEqual(whale.selectedIndex, whale.tiles.count - 1)

    def test_overlays_open_dispatch_confirm_and_close(self):
        window = self._new_window("classic")
        root = window.rootObject()

        # Options overlay
        window.system_action("options")
        wait(60)
        item = window._overlay_item()
        self.assertIsNotNone(item)
        self.assertTrue(bool(root.property("overlayOpen")))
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


if __name__ == "__main__":
    unittest.main()
