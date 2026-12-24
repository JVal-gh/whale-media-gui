"""Unit and offscreen QML tests for WhaleBackgroundItem and BackgroundLayer.qml."""

from __future__ import annotations

import ast
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtQuick import QQuickView

from media_center.ui.qml_background import (
    WhaleBackgroundItem,
    register_background_qml_types,
)
from media_center.ui.qml_bridge import BACKGROUND_QML_PATH


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def make_temp_image(directory: str, name: str = "wallpaper.png") -> Path:
    path = Path(directory) / name
    image = QImage(320, 180, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#2c4f8a"))
    image.save(str(path), "PNG")
    return path


def paint_item(item: WhaleBackgroundItem, width: int = 640, height: int = 360) -> QImage:
    item.setWidth(width)
    item.setHeight(height)
    canvas = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(QColor("#000000"))
    painter = QPainter(canvas)
    try:
        item.paint(painter)
    finally:
        painter.end()
    return canvas


class QmlBackgroundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        register_background_qml_types()

    def test_no_qtwidgets_import(self):
        path = Path(__file__).resolve().parents[1] / "src" / "media_center" / "ui" / "qml_background.py"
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
        self.assertEqual(offenders, [], f"QtWidgets import found in qml_background.py: {offenders}")

    def test_modes_and_invalid_fallback(self):
        item = WhaleBackgroundItem()
        item.setVisible(True)
        self.assertEqual(item.mode, "none")

        img = paint_item(item)
        self.assertEqual(img.pixelColor(10, 10), QColor("#0b0e14"))

        item.apply("particles")
        self.assertEqual(item.mode, "particles")
        self.assertTrue(item._timer.isActive())
        self.assertEqual(item._timer.interval(), 33)
        img_particles = paint_item(item)
        self.assertFalse(img_particles.isNull())

        item.apply("particles_prerender")
        self.assertEqual(item.mode, "particles_prerender")
        self.assertTrue(item._timer.isActive())
        self.assertEqual(item._timer.interval(), 50)
        img_prerender = paint_item(item)
        self.assertFalse(img_prerender.isNull())

        with tempfile.TemporaryDirectory() as tmpdir:
            image_path = make_temp_image(tmpdir)
            item.apply("image", str(image_path))
            self.assertEqual(item.mode, "image")
            self.assertEqual(item.imagePath, str(image_path))
            self.assertFalse(item._timer.isActive())
            img_wallpaper = paint_item(item)
            self.assertFalse(img_wallpaper.isNull())
            self.assertNotEqual(img_wallpaper.pixelColor(10, 10), QColor("#0b0e14"))

            fake_image = QImage(str(image_path))
            with patch(
                "media_center.ui.qml_background.read_system_wallpaper",
                return_value=(str(image_path), fake_image),
            ):
                item.apply("system")
                self.assertEqual(item.mode, "system")
                wait(120)
                img_system = paint_item(item)
                self.assertFalse(img_system.isNull())

        item.apply("invalid-mode")
        self.assertEqual(item.mode, "none")
        self.assertFalse(item._timer.isActive())
        self.assertFalse(item._system_timer.isActive())

    def test_suspend_freezes_elapsed_and_stops_timer(self):
        item = WhaleBackgroundItem()
        item.setVisible(True)
        item.apply("particles")
        wait(60)
        self.assertTrue(item._timer.isActive())

        item.suspendRendering()
        self.assertTrue(item.suspended)
        self.assertFalse(item._timer.isActive())
        elapsed_frozen = item.particleElapsed()
        wait(80)
        self.assertEqual(item.particleElapsed(), elapsed_frozen)

        item.resumeRendering()
        self.assertFalse(item.suspended)
        self.assertTrue(item._timer.isActive())
        wait(40)
        self.assertGreaterEqual(item.particleElapsed(), elapsed_frozen)

    def test_accent_color_change(self):
        item = WhaleBackgroundItem()
        item.setWidth(640)
        item.setHeight(360)
        item.setVisible(True)
        item.apply("particles")
        item.accentColor = QColor("#35d5e5")
        self.assertEqual(item.accentColor, QColor("#35d5e5"))
        paint_item(item)

        item.apply("particles_prerender")
        previous_color = item._prerender.color
        item.accentColor = QColor("#ff9944")
        paint_item(item)
        self.assertNotEqual(item._prerender.color, previous_color)

    def test_background_layer_qml_loads_in_qquickview(self):
        view = QQuickView()
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(BACKGROUND_QML_PATH)))
        self.assertEqual(view.status(), QQuickView.Status.Ready, str(view.errors()))
        self.assertEqual(view.errors(), [])

        root = view.rootObject()
        self.assertIsNotNone(root)
        surface = root.findChild(object, "backgroundSurface")
        self.assertIsNotNone(surface)

        for width, height in ((1280, 720), (1920, 1080)):
            view.resize(width, height)
            view.show()
            for mode in ("none", "particles", "particles_prerender"):
                root.apply(mode, "")
                wait(40)
                self.assertEqual(str(root.property("mode")), mode)
            root.setProperty("suspended", True)
            self.assertTrue(bool(root.property("suspended")))
            root.setProperty("suspended", False)
            self.assertFalse(bool(root.property("suspended")))
            self.assertEqual(view.errors(), [])
            view.hide()

        view.close()
        view.deleteLater()


if __name__ == "__main__":
    unittest.main()
