"""Unit and offscreen QML tests for management overlays (M4-D)."""

from __future__ import annotations

import ast
import os
from pathlib import Path
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QEventLoop, QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView

from media_center.ui.qml_management_overlays import (
    BLUETOOTH_OVERLAY_QML_PATH,
    ICON_PICKER_OVERLAY_QML_PATH,
    TILE_MANAGER_OVERLAY_QML_PATH,
)
from media_center.ui.qml_overlays import register_overlay_qml_types


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class FakeBluetoothService(QObject):
    changed = Signal()
    error = Signal(str)
    prompt = Signal(object)

    def __init__(self):
        super().__init__()
        self.scanning = False
        self.properties = {"Alias": "NUC-BT", "Powered": True, "Discoverable": False, "Discovering": False}
        self.devices = {
            "/org/bluez/hci0/dev_AA_BB": {
                "Alias": "Xbox Wireless Controller",
                "Address": "AA:BB:CC:DD:EE:FF",
                "Connected": False,
                "Paired": True,
                "Trusted": True,
                "Blocked": False,
            }
        }
        self.calls = []

    def start(self):
        self.calls.append(("start",))
        self.changed.emit()

    def toggle_scan(self):
        self.scanning = not self.scanning
        self.properties["Discovering"] = self.scanning
        self.calls.append(("toggle_scan", self.scanning))
        self.changed.emit()

    def set_adapter(self, key, value):
        self.properties[key] = value
        self.calls.append(("set_adapter", key, value))
        self.changed.emit()

    def call_device(self, path, method):
        self.calls.append(("call_device", path, method))
        if method == "Connect":
            self.devices[path]["Connected"] = True
        elif method == "Disconnect":
            self.devices[path]["Connected"] = False
        elif method == "Pair":
            self.devices[path]["Paired"] = True
        self.changed.emit()

    def set_device(self, path, key, value):
        self.devices[path][key] = value
        self.calls.append(("set_device", path, key, value))
        self.changed.emit()

    def remove_device(self, path):
        self.calls.append(("remove_device", path))
        self.devices.pop(path, None)
        self.changed.emit()


class QmlManagementOverlaysTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        register_overlay_qml_types()

    def _load_view(self, path: Path, width: int = 1280, height: int = 720) -> QQuickView:
        view = QQuickView()
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(path)))
        self.assertEqual(view.status(), QQuickView.Status.Ready, f"{path.name}: {view.errors()}")
        self.assertEqual(view.errors(), [], f"{path.name}: {view.errors()}")
        view.resize(width, height)
        view.show()
        wait(30)
        self.addCleanup(view.deleteLater)
        self.addCleanup(view.close)
        return view

    def test_no_qtwidgets_or_top_level_dbus_import(self):
        path = Path(__file__).resolve().parents[1] / "src" / "media_center" / "ui" / "qml_management_overlays.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        widget_offenders = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "QtWidgets" in alias.name:
                        widget_offenders.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if "QtWidgets" in module:
                    widget_offenders.append(module)
        self.assertEqual(widget_offenders, [])

        top_dbus = []
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "dbus" or alias.name.startswith("dbus."):
                        top_dbus.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module == "dbus" or module.startswith("dbus."):
                    top_dbus.append(module)
        self.assertEqual(top_dbus, [])

    def test_icon_picker_overlay(self):
        view = self._load_view(ICON_PICKER_OVERLAY_QML_PATH)
        root = view.rootObject()
        picker = root.findChild(object, "iconPickerController")
        self.assertIsNotNone(picker)

        selected = []
        cancelled = []
        root.iconSelected.connect(selected.append)
        root.cancelled.connect(lambda: cancelled.append(True))

        root.setQuery("jellyfin")
        icons = picker.property("icons")
        self.assertTrue(any(item["value"] == "brand:jellyfin" for item in icons))
        root.activateFocused()
        self.assertEqual(selected, ["brand:jellyfin"])

        root.setQuery("mando")
        icons_mando = picker.property("icons")
        self.assertGreaterEqual(len(icons_mando), 1)

        root.goBack()
        self.assertEqual(len(cancelled), 1)
        self.assertEqual(view.errors(), [])

    def test_tile_manager_overlay(self):
        sample_tiles = [
            {"id": "bt", "name": "Bluetooth", "description": "BT", "icon": "⌁", "type": "builtin", "value": "bluetooth"},
            {"id": "desk", "name": "Ver escritorio", "description": "XFCE", "icon": "▣", "type": "builtin", "value": "desktop"},
            {"id": "ml", "name": "Moonlight", "description": "PC", "icon": "◉", "type": "command", "value": "moonlight"},
        ]
        for width, height in ((1280, 720), (1920, 1080)):
            with self.subTest(size=(width, height)):
                view = self._load_view(TILE_MANAGER_OVERLAY_QML_PATH, width, height)
                root = view.rootObject()
                mgr = root.findChild(object, "tileManagerController")
                self.assertIsNotNone(mgr)

                saved = []
                reloaded = []
                root.saveRequested.connect(saved.append)
                root.reloadRequested.connect(lambda: reloaded.append(True))

                root.loadTiles(sample_tiles)
                self.assertTrue(mgr.isLocked(0))
                self.assertTrue(mgr.isLocked(1))
                self.assertFalse(mgr.isLocked(2))
                self.assertFalse(mgr.startEdit(0))
                self.assertFalse(mgr.deleteTile(0))

                # Invalid command rejected by shlex
                mgr.startAdd()
                mgr.setDraftField("name", "BadCmd")
                mgr.setDraftField("value", 'echo "unterminated')
                self.assertFalse(mgr.saveDraft())
                self.assertTrue(len(str(mgr.property("commandError"))) > 0)

                # Kiosk mode bypasses shlex
                mgr.setDraftFlag("kiosk", True)
                self.assertTrue(mgr.saveDraft())
                self.assertEqual(len(mgr.property("tiles")), 4)

                # Delete custom tile
                self.assertTrue(mgr.deleteTile(3))
                self.assertEqual(len(mgr.property("tiles")), 3)

                # Save problem + reload
                root.showSaveProblem("Conflicto", "Otro proceso modificó el catálogo", True)
                self.assertEqual(str(root.property("page")), "save_problem")
                mgr.requestReload()
                self.assertEqual(len(reloaded), 1)

                mgr.requestSave()
                self.assertEqual(len(saved), 1)
                self.assertEqual(len(saved[0]), 3)
                self.assertEqual(view.errors(), [])

    def test_bluetooth_overlay(self):
        view = self._load_view(BLUETOOTH_OVERLAY_QML_PATH)
        root = view.rootObject()
        bt = root.findChild(object, "bluetoothController")
        self.assertIsNotNone(bt)

        service = FakeBluetoothService()
        bt.set_service(service)

        closed = []
        root.closed.connect(lambda: closed.append(True))

        self.assertEqual(len(bt.property("devices")), 1)
        bt.runAction("scan", -1)
        self.assertTrue(bool(bt.property("scanning")))
        bt.runAction("connect", 0)
        self.assertTrue(bt.property("devices")[0]["connected"])
        bt.runAction("trust", 0)
        self.assertFalse(bt.property("devices")[0]["trusted"])
        bt.runAction("block", 0)
        self.assertTrue(bt.property("devices")[0]["blocked"])
        bt.runAction("info", 0)
        self.assertEqual(str(root.property("page")), "info")
        root.goBack()
        self.assertEqual(str(root.property("page")), "main")

        # Prompt confirmation flow
        replied = []
        service.prompt.emit(("Emparejar mando", "confirm", lambda: replied.append(True), lambda err: replied.append(err)))
        self.assertEqual(str(root.property("page")), "prompt")
        bt.acceptPrompt("Aceptar")
        self.assertEqual(replied, [True])

        root.goBack()
        self.assertEqual(len(closed), 1)
        self.assertEqual(view.errors(), [])


if __name__ == "__main__":
    unittest.main()
