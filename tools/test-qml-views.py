"""Unit and offscreen QML tests for WhaleController, TileListModel, and QML home views."""

from __future__ import annotations

import os
from pathlib import Path
import re
import unittest
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QEventLoop, QModelIndex, QSize, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from media_center.ui.qml_bridge import (
    CAROUSEL_QML_PATH,
    CLASSIC_QML_PATH,
    TileIconProvider,
    TileListModel,
    WhaleController,
    create_quick_view,
)


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def sample_catalog(count: int = 7) -> list[dict]:
    items = [
        {"id": "builtin-0", "name": "Moonlight", "description": "PC gaming", "icon": "◉", "type": "command", "value": "moonlight"},
        {"id": "builtin-1", "name": "Bluetooth", "description": "Mando y dispositivos", "icon": "⌁", "type": "builtin", "value": "bluetooth"},
        {"id": "builtin-2", "name": "Ver escritorio", "description": "XFCE", "icon": "▣", "type": "builtin", "value": "desktop"},
    ]
    for i in range(3, count):
        items.append({
            "id": f"custom-{i}",
            "name": f"App {i}",
            "description": f"Descripción {i}",
            "icon": "◈",
            "type": "command",
            "value": f"/bin/app{i}",
        })
    return items[:count]


class TileListModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_roles_reorder_and_icon_revision(self):
        model = TileListModel()
        catalog = sample_catalog(4)
        model.set_tiles(catalog, [2, 0, 1, 3], icon_revision=1)
        self.assertEqual(model.rowCount(), 4)
        self.assertEqual(model.count, 4)
        self.assertEqual(model.ordered_app_indices(), [2, 0, 1, 3])
        self.assertEqual(model.row_for_tile_id("builtin-0"), 1)
        self.assertEqual(model.row_for_app_index(2), 0)
        self.assertTrue(model.data(model.index(0, 0), TileListModel.IsHeroRole))
        self.assertEqual(model.data(model.index(0, 0), TileListModel.IconSourceRole), "image://tileicons/2?v=1")

        # Forward move (0 -> 2)
        self.assertTrue(model.move_tile(0, 2))
        self.assertEqual(model.ordered_app_indices(), [0, 1, 2, 3])
        # Backward move (3 -> 0)
        self.assertTrue(model.move_tile(3, 0))
        self.assertEqual(model.ordered_app_indices(), [3, 0, 1, 2])
        self.assertFalse(model.move_tile(1, 1))
        self.assertFalse(model.move_tile(-1, 2))

        self.assertEqual(model.bump_icon_revision(), 2)
        self.assertEqual(model.data(model.index(1, 0), TileListModel.IconSourceRole), "image://tileicons/0?v=2")
        self.assertIsNone(model.data(QModelIndex(), TileListModel.NameRole))


class WhaleControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_properties_signals_and_slots(self):
        controller = WhaleController()
        controller.set_tiles(sample_catalog(4))
        controller.set_active_theme("carousel")
        self.assertEqual(controller.activeTheme, "carousel")
        controller.set_selected_index(2)
        self.assertEqual(controller.selectedIndex, 2)
        self.assertEqual(controller.selectedTitle, "Ver escritorio")
        controller.set_selected_index(99)
        self.assertEqual(controller.selectedIndex, 3)

        controller.set_tiles_focused(False)
        self.assertFalse(controller.tilesFocused)
        controller.set_reordering(True)
        self.assertTrue(controller.reordering)
        controller.set_scale_factor(1.5)
        self.assertAlmostEqual(controller.scaleFactor, 1.5)
        controller.set_suspended(True)
        self.assertTrue(controller.suspended)
        controller.refresh_theme_colors("#35d5e5")
        self.assertEqual(controller.accentColor, QColor("#35d5e5"))

        activated = Mock()
        selected = Mock()
        moved = Mock()
        reordered = Mock()
        controller.tileActivated.connect(activated)
        controller.tileSelected.connect(selected)
        controller.moveRequested.connect(moved)
        controller.reorderToggled.connect(reordered)

        controller.activateTile(1)
        controller.selectTile(2)
        controller.move(-1, 0)
        controller.toggleReorder()

        activated.assert_called_once_with(1)
        selected.assert_called_once_with(2)
        moved.assert_called_once_with(-1, 0)
        reordered.assert_called_once()


class TileIconProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_icon_provider_handles_special_and_out_of_range_ids(self):
        catalog = sample_catalog(3)
        catalog.append({"id": "brand", "name": "Jellyfin", "description": "", "icon": "brand:jellyfin", "type": "command", "value": "xdg-open http://x"})
        provider = TileIconProvider(lambda: catalog)
        for icon_id in ("0?v=1", "1?v=1", "2?v=1", "3?v=1", "99?v=1", "bad"):
            size = QSize()
            image = provider.requestImage(icon_id, size, QSize(40, 40))
            self.assertFalse(image.isNull(), icon_id)
            self.assertGreater(size.width(), 0)
            self.assertGreater(size.height(), 0)


class QmlViewsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_carousel_view_loads_suspends_and_activates(self):
        catalog = sample_catalog(5)
        controller = WhaleController()
        controller.set_active_theme("carousel")
        controller.set_tiles(catalog)
        view = create_quick_view(CAROUSEL_QML_PATH, controller, lambda: catalog)
        self.addCleanup(view.deleteLater)
        view.resize(1280, 330)
        view.show()
        wait(150)

        root = view.rootObject()
        self.assertIsNotNone(root)
        strip = root.findChild(object, "strip")
        self.assertIsNotNone(strip)

        activated = Mock()
        controller.tileActivated.connect(activated)
        controller.activateTile(0)
        activated.assert_called_once_with(0)

        # Suspend while moving: x must jump immediately to target when suspended, and not drift.
        controller.set_suspended(True)
        controller.set_selected_index(2)
        wait(120)
        x_suspended = float(strip.property("x"))
        expected_x = 12.0 - 2 * 278.0
        self.assertAlmostEqual(x_suspended, expected_x, delta=1.0)

        controller.set_tiles_focused(False)
        self.assertFalse(bool(root.property("tilesFocused")))
        controller.set_suspended(False)
        view.close()

    def test_classic_grid_view_layouts_3_7_and_9_tiles(self):
        for count in (3, 7, 9):
            with self.subTest(count=count):
                catalog = sample_catalog(count)
                controller = WhaleController()
                controller.set_active_theme("classic")
                controller.set_tiles(catalog)
                view = create_quick_view(CLASSIC_QML_PATH, controller, lambda c=catalog: c)
                view.resize(1280, 600)
                view.show()
                wait(80)
                root = view.rootObject()
                self.assertIsNotNone(root)
                self.assertEqual(int(root.property("totalTiles")), count)
                expected_rows = max(2, (count - 1 + 2) // 3)
                self.assertEqual(int(root.property("extraRows")), expected_rows)
                controller.set_selected_index(1)
                controller.set_tiles_focused(False)
                self.assertFalse(bool(root.property("tilesFocused")))
                view.close()
                view.deleteLater()

    def test_legacy_widget_views_removed(self):
        src_root = Path(__file__).resolve().parents[1] / "src" / "media_center" / "ui"
        self.assertFalse((src_root / "quick_carousel.qml").exists())
        forbidden = re.compile(r"\b(CarouselScrollArea|CarouselTile|ThemeTile|MediaCard)\b")
        offenders = []
        for path in sorted(src_root.rglob("*.py")):
            if forbidden.search(path.read_text(encoding="utf-8")):
                offenders.append(str(path.relative_to(src_root)))
        self.assertEqual(offenders, [], f"Legacy duplicated widgets still referenced: {offenders}")


if __name__ == "__main__":
    unittest.main()
