"""Unit and offscreen QML tests for lightweight overlays (M4-C)."""

from __future__ import annotations

import ast
import os
from pathlib import Path
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView

from media_center.ui.qml_overlays import (
    POWER_CONFIRMATION_OVERLAY_QML_PATH,
    RESYNC_OVERLAY_QML_PATH,
    TEXT_KEYBOARD_OVERLAY_QML_PATH,
    THEME_OPTIONS_OVERLAY_QML_PATH,
    register_overlay_qml_types,
)


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class QmlOverlaysTests(unittest.TestCase):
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

    def test_no_qtwidgets_import(self):
        path = Path(__file__).resolve().parents[1] / "src" / "media_center" / "ui" / "qml_overlays.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        offenders = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "QtWidgets" in alias.name:
                        offenders.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if "QtWidgets" in module:
                    offenders.append(module)
        self.assertEqual(offenders, [], f"QtWidgets import found in qml_overlays.py: {offenders}")

    def test_power_confirmation_overlay(self):
        view = self._load_view(POWER_CONFIRMATION_OVERLAY_QML_PATH)
        root = view.rootObject()
        confirmed = []
        cancelled = []
        root.confirmed.connect(confirmed.append)
        root.cancelled.connect(lambda: cancelled.append(True))

        for action in ("reboot", "poweroff", "close", "logout"):
            root.setProperty("action", action)
            root.setProperty("selectedIndex", 0)
            root.moveFocus(1, 0)
            self.assertEqual(int(root.property("selectedIndex")), 1)
            root.activateFocused()

        self.assertEqual(confirmed, ["reboot", "poweroff", "close", "logout"])
        root.goBack()
        self.assertEqual(len(cancelled), 1)
        self.assertEqual(view.errors(), [])

    def test_resync_overlay(self):
        view = self._load_view(RESYNC_OVERLAY_QML_PATH)
        root = view.rootObject()
        requested = []
        cancelled = []
        finished = []
        root.resyncRequested.connect(lambda: requested.append(True))
        root.cancelled.connect(lambda: cancelled.append(True))
        root.finished.connect(finished.append)

        root.showConfirm()
        self.assertEqual(str(root.property("stage")), "confirm")
        root.moveFocus(1, 0)
        root.activateFocused()
        self.assertEqual(len(requested), 1)
        self.assertEqual(str(root.property("stage")), "running")

        # Cannot cancel while running.
        root.goBack()
        self.assertEqual(len(cancelled), 0)
        self.assertEqual(len(finished), 0)

        root.showComplete(True, "Conectado")
        self.assertEqual(str(root.property("stage")), "done")
        self.assertTrue(bool(root.property("succeeded")))
        root.activateFocused()
        self.assertEqual(finished, [True])

        root.showConfirm()
        root.goBack()
        self.assertEqual(len(cancelled), 1)
        self.assertEqual(view.errors(), [])

    def test_text_keyboard_overlay(self):
        view = self._load_view(TEXT_KEYBOARD_OVERLAY_QML_PATH)
        root = view.rootObject()
        kb = root.findChild(object, "keyboardController")
        self.assertIsNotNone(kb)

        accepted = []
        cancelled = []
        root.accepted.connect(accepted.append)
        root.cancelled.connect(lambda: cancelled.append(True))

        root.open("hola", "Ruta")
        self.assertEqual(str(root.property("text")), "hola")
        self.assertEqual(str(root.property("title")), "Ruta")

        kb.pressKey("Mayús")
        self.assertTrue(bool(kb.property("upper")))
        kb.pressKey("A")
        self.assertEqual(str(root.property("text")), "holaA")
        self.assertFalse(bool(kb.property("upper")))

        kb.pressKey("Símbolos")
        self.assertTrue(bool(kb.property("symbols")))
        kb.pressKey("Borrar")
        self.assertEqual(str(root.property("text")), "hola")

        kb.pressKey("Aceptar")
        self.assertEqual(accepted, ["hola"])

        kb.pressKey("Cancelar")
        self.assertEqual(len(cancelled), 1)
        self.assertEqual(view.errors(), [])

    def test_theme_options_overlay(self):
        for width, height in ((1280, 720), (1920, 1080)):
            with self.subTest(size=(width, height)):
                view = self._load_view(THEME_OPTIONS_OVERLAY_QML_PATH, width, height)
                root = view.rootObject()
                closed = []
                themes = []
                languages = []
                accents = []
                backgrounds = []
                root.closed.connect(lambda: closed.append(True))
                root.themeApplied.connect(themes.append)
                root.languageApplied.connect(languages.append)
                root.accentApplied.connect(accents.append)
                root.backgroundApplied.connect(lambda m, p: backgrounds.append((m, p)))

                root.openPage("interface")
                self.assertEqual(str(root.property("page")), "interface")
                root.openPage("themes")
                root.setProperty("listIndex", 1)
                root.activateFocused()
                self.assertEqual(themes, ["carousel"])
                root.goBack()
                self.assertEqual(str(root.property("page")), "interface")

                root.openPage("accent")
                root.setProperty("listIndex", 2)
                root.activateFocused()
                self.assertEqual(len(accents), 1)

                root.openPage("background")
                root.setProperty("listIndex", 1)
                root.activateFocused()
                self.assertEqual(backgrounds, [("particles", "")])

                root.openPage("language")
                root.setProperty("listIndex", 1)
                root.activateFocused()
                self.assertEqual(languages, ["en"])

                for subpage in ("screen_sleep", "keyboard", "mapping", "storage", "about"):
                    root.openPage(subpage)
                    self.assertEqual(str(root.property("page")), subpage)
                    root.goBack()
                    self.assertEqual(str(root.property("page")), "options")

                root.goBack()
                self.assertEqual(len(closed), 1)
                self.assertEqual(view.errors(), [])


if __name__ == "__main__":
    unittest.main()
