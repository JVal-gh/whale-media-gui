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

    def test_particle_scale_progress_clamping_and_no_extra_files(self):
        from PySide6.QtCore import QSettings
        from media_center.ui import qml_background as bg_mod
        from media_center.ui.prerender_particles import PrerenderParticles, clamp_particle_scale

        self.assertEqual(clamp_particle_scale(0.1), 0.5)
        self.assertEqual(clamp_particle_scale(5.0), 5.0)
        self.assertEqual(clamp_particle_scale(9.0), 5.0)
        self.assertEqual(clamp_particle_scale("bad"), 1.0)
        self.assertEqual(clamp_particle_scale(1.75), 1.75)

        item = WhaleBackgroundItem()
        item.setVisible(True)
        item.setWidth(640)
        item.setHeight(360)

        # Direct particles mode renders larger footprint with higher particleScale.
        item.apply("particles")
        item.suspendRendering()
        item.particleScale = 0.5
        small_img = paint_item(item)
        item.particleScale = 5.0
        large_img = paint_item(item)

        def non_bg_pixels(image: QImage) -> int:
            bg = QColor("#05070b")
            count = 0
            for y in range(0, image.height(), 2):
                for x in range(0, image.width(), 2):
                    if image.pixelColor(x, y) != bg:
                        count += 1
            return count

        self.assertGreater(non_bg_pixels(large_img), non_bg_pixels(small_img))

        # Prerendered sprites rebuild in memory with 0->1 progress and create no extra files.
        with tempfile.TemporaryDirectory() as tmpdir:
            cwd = Path.cwd()
            try:
                os.chdir(tmpdir)
                engine = PrerenderParticles(item._particles)
                progress_events = []
                engine.prepare(accent=QColor("#35d5e5"), scale=5.0, progress_callback=lambda d, t: progress_events.append((d, t)))
                self.assertTrue(progress_events)
                self.assertEqual(progress_events[-1][0], progress_events[-1][1])
                self.assertEqual(max(size for size, _level in engine.sprites), 30)
                engine.advance(100, 640, 360, full_frame=True, accent=QColor("#35d5e5"), scale=5.0)
                self.assertEqual(len(engine.positions), len(item._particles))
                old_sprite_keys = set(engine.sprites.keys())
                step_events = list(engine.iter_prepare(accent=QColor("#35d5e5"), scale=0.75))
                self.assertEqual(step_events[-1][0], step_events[-1][1])
                self.assertNotEqual(set(engine.sprites.keys()), old_sprite_keys)
                self.assertEqual(list(Path(tmpdir).iterdir()), [])
            finally:
                os.chdir(cwd)

        # loadFromSettings picks up background/particle_scale and clamps it.
        with tempfile.TemporaryDirectory() as tmpdir:
            ini = Path(tmpdir) / "settings.ini"
            settings = QSettings(str(ini), QSettings.Format.IniFormat)
            settings.setValue("background/mode", "particles_prerender")
            settings.setValue("background/particle_scale", 5.0)
            settings.sync()
            with patch.object(bg_mod, "QSettings", lambda *_a, **_kw: QSettings(str(ini), QSettings.Format.IniFormat)):
                loaded = WhaleBackgroundItem()
                loaded.setWidth(320)
                loaded.setHeight(180)
                loaded.loadFromSettings()
                self.assertEqual(loaded.mode, "particles_prerender")
                self.assertAlmostEqual(loaded.particleScale, 5.0)
                self.assertAlmostEqual(loaded._prerender.scale, 5.0)
                paint_item(loaded, 320, 180)
                loaded.particleScale = 1.5
                self.assertAlmostEqual(loaded.particleScale, 1.5)
                self.assertAlmostEqual(loaded._prerender.scale, 1.5)


if __name__ == "__main__":
    unittest.main()
