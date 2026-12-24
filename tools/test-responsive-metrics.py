"""Responsive geometry/render regression; no MainWindow, display or services.

Run with QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software. To run only
the pure Python tests on a host without Qt, append MetricsTests.
"""

from __future__ import annotations

import itertools
import os
from pathlib import Path
import sys
import tomllib
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_SCALE_FACTOR", "1")

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from media_center.ui.responsive import compute_scale, responsive_metrics, scale_stylesheet

RESOLUTIONS = ((1280, 720, 0.75), (1920, 1080, 1.0),
               (2560, 1440, 1.33), (3840, 2160, 2.0))
LAYOUT = tomllib.loads((SRC / "media_center/ui/layout.toml").read_text(encoding="utf-8"))


class MetricsTests(unittest.TestCase):
    def test_scales_and_legibility(self):
        for width, height, expected in RESOLUTIONS:
            with self.subTest(resolution=(width, height)):
                scale = compute_scale(width, height)
                self.assertEqual(scale, expected)
                metrics = responsive_metrics(scale, LAYOUT)
                self.assertGreaterEqual(metrics["card_title_px"], 16)
                self.assertGreaterEqual(metrics["card_desc_px"], 12)
                self.assertGreaterEqual(metrics["icon_source_size"], metrics["icon_size"])
                self.assertLess(metrics["header_height"] + metrics["ribbon_height"], height)
        four_k = responsive_metrics(2)
        self.assertEqual(four_k["icon_source_size"], 80)
        self.assertEqual(four_k["card_title_px"], 48)
        self.assertEqual(four_k["card_desc_px"], 30)

    def test_config_and_aspect_ratio(self):
        self.assertEqual(compute_scale(2560, 1080), 1)
        self.assertEqual(compute_scale(1920, 1440), 1)
        self.assertEqual(compute_scale(1280, 720, {"scale_base": {"width": 1280, "height": 720}}), 1)
        with self.assertRaises(ValueError):
            compute_scale(0, 1080)
        config = {"margins": {"left": 0, "right": 70}, "header_height": 200,
                  "outer_spacing": 30, "section_spacing": 20, "card_spacing": 10}
        metrics = responsive_metrics(2, config)
        self.assertEqual(metrics["margins"], {"left": 0, "right": 140, "top": 88, "bottom": 68})
        self.assertEqual(metrics["header_height"], 400)
        self.assertEqual(metrics["outer_spacing"], 60)
        self.assertEqual(metrics["section_spacing"], 40)
        self.assertEqual(metrics["card_spacing"], 20)

    def test_stylesheet_compatibility(self):
        self.assertEqual(scale_stylesheet("font-size: 20px; margin: -4px;", 2),
                         "font-size: 40px; margin: -8px;")
        self.assertEqual(scale_stylesheet("font-size: 20px; margin: 4px;", 2, menu_text=True),
                         "font-size: 44px; margin: 8px;")


def descendants(item):
    for child in item.childItems():
        yield child
        yield from descendants(child)


class QmlResponsiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QEventLoop, QObject, QPointF, QRectF, QTimer, qInstallMessageHandler
        from PySide6.QtQuick import QQuickItem, QQuickWindow, QSGRendererInterface
        from PySide6.QtWidgets import QApplication
        from media_center.ui.qml_bridge import (
            CAROUSEL_QML_PATH, CLASSIC_QML_PATH, WhaleController, create_quick_view,
        )

        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)
        cls.app = QApplication.instance() or QApplication([])
        cls.paths = {"carousel": CAROUSEL_QML_PATH, "classic": CLASSIC_QML_PATH}
        cls.controller_type = WhaleController
        cls.create_view = staticmethod(create_quick_view)
        cls.QEventLoop, cls.QTimer, cls.QObject = QEventLoop, QTimer, QObject
        cls.QPointF, cls.QRectF, cls.QQuickItem = QPointF, QRectF, QQuickItem
        cls.messages = []
        cls.previous_handler = qInstallMessageHandler(
            lambda kind, context, message: cls.messages.append(message))
        cls.addClassCleanup(qInstallMessageHandler, cls.previous_handler)

    def wait(self, ms=80):
        loop = self.QEventLoop()
        self.QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def rect(self, item, relative_to):
        point = item.mapToItem(relative_to, self.QPointF(0, 0))
        return self.QRectF(point, self.QPointF(point.x() + item.width(), point.y() + item.height()))

    def assert_inside(self, inner, outer):
        self.assertTrue(outer.adjusted(-0.5, -0.5, 0.5, 0.5).contains(inner),
                        f"{inner} outside {outer}")

    def assert_disjoint(self, first, second):
        intersection = first.intersected(second)
        self.assertTrue(intersection.width() <= 0.5 or intersection.height() <= 0.5,
                        f"overlap {intersection}: {first}, {second}")

    def check_cards(self, view, theme, count, selected, metrics):
        root = view.rootObject()
        cards = {item.objectName(): item for item in descendants(root)
                 if item.objectName().startswith("tileCard")}
        self.assertEqual(len(cards), count)
        viewport = self.QRectF(0, 0, root.width(), root.height())
        rects = []
        for index in range(count):
            card = cards[f"tileCard{index}"]
            rect = self.rect(card, root)
            rects.append(rect)
            if theme == "classic" or index == selected:
                # The moving carousel intentionally clips non-selected cards at its edges.
                self.assert_inside(rect, viewport)
            children = {item.objectName(): item for item in card.childItems()}
            icon, column = children["tileIcon"], children["tileText"]
            bounds = self.QRectF(0, 0, card.width(), card.height())
            icon_rect, text_rect = self.rect(icon, card), self.rect(column, card)
            self.assert_inside(icon_rect, bounds)
            self.assert_inside(text_rect, bounds)
            self.assert_disjoint(icon_rect, text_rect)
            self.assertEqual(icon.width(), metrics["icon_size"])
            self.assertEqual(icon.height(), metrics["icon_size"])
            self.assertTrue(icon.property("loaded"), "tile icon did not load")
            self.assertGreaterEqual(icon.property("sourceSize").width(), metrics["icon_size"])
            texts = column.childItems()
            self.assertEqual(len(texts), 2)
            for item in texts:
                self.assert_inside(self.rect(item, card), text_rect)
                self.assertGreater(item.height(), 0)
            self.assert_disjoint(self.rect(texts[0], card), self.rect(texts[1], card))
        for first, second in itertools.combinations(rects, 2):
            self.assert_disjoint(first, second)

        frame = view.grabFramebuffer()
        self.assertFalse(frame.isNull())
        self.assertEqual((frame.width(), frame.height()), (view.width(), view.height()))
        selected_rect = rects[selected]
        x, y = int(selected_rect.center().x()), int(selected_rect.center().y())
        self.assertGreater(frame.pixelColor(x, y).alpha(), 0, "selected card did not render")

    def test_render_and_geometry(self):
        for width, height, scale in RESOLUTIONS:
            metrics = responsive_metrics(compute_scale(width, height, LAYOUT), LAYOUT)
            margin = metrics["margins"]
            content_width = width - margin["left"] - margin["right"]
            # Reserve the actual shell margins/header/spacing plus heading and footer
            # budget (150 baseline pixels) rather than giving tiles the entire display.
            available_height = height - margin["top"] - margin["bottom"] - metrics["header_height"]
            available_height -= 3 * metrics["outer_spacing"] + round(150 * scale)
            for theme, count in itertools.product(self.paths, (3, 7, 9)):
                with self.subTest(resolution=(width, height), theme=theme, tiles=count):
                    catalog = [{"id": f"tile-{i}", "name": f"Aplicación multimedia {i}",
                                "description": "Descripción larga para comprobar el ajuste de texto en tarjetas",
                                "icon": "◈", "type": "command", "value": "true"}
                               for i in range(count)]
                    controller = self.controller_type()
                    controller.set_active_theme(theme)
                    controller.set_tiles(catalog)
                    controller.set_scale_factor(scale)
                    self.messages.clear()
                    view = self.create_view(self.paths[theme], controller, lambda: catalog)
                    try:
                        view.resize(content_width, metrics["ribbon_height"] if theme == "carousel" else available_height)
                        view.show()
                        self.wait(350)
                        root = view.rootObject()
                        self.assertIsNotNone(root)
                        self.assertAlmostEqual(root.property("scaleFactor"), scale)
                        tokens = root.findChild(self.QObject, "themeMetrics")
                        self.assertIsNotNone(tokens)
                        for qml, python in (("cardTitlePx", "card_title_px"), ("cardDescPx", "card_desc_px"),
                                            ("iconSize", "icon_size"), ("iconSourceSize", "icon_source_size")):
                            self.assertEqual(tokens.property(qml), metrics[python])
                        self.check_cards(view, theme, count, 0, metrics)
                        controller.set_selected_index(count - 1)
                        self.wait(350)
                        self.check_cards(view, theme, count, count - 1, metrics)
                        if theme == "carousel":
                            controller.set_reordering(True)
                            self.wait(350)
                            self.check_cards(view, theme, count, count - 1, metrics)
                            controller.set_suspended(True)
                            controller.set_selected_index(1)
                            self.wait()
                            strip = root.findChild(self.QObject, "strip")
                            self.assertAlmostEqual(strip.property("x"), root.property("ribbonTarget"), delta=0.5)
                            self.check_cards(view, theme, count, 1, metrics)
                        self.assertEqual(list(view.errors()), [])
                        self.assertFalse([message for message in self.messages if ".qml:" in message], self.messages)
                    finally:
                        view.close()
                        view.deleteLater()
                        self.wait(10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
