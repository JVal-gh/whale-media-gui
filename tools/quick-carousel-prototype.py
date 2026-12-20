#!/usr/bin/env python3
"""Isolated Qt Quick carousel experiment. Does not alter Whale settings."""
import sys
from pathlib import Path
from PySide6.QtCore import QUrl
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from media_center.ui.main_window import DEFAULT_APP_ITEMS

app = QApplication(sys.argv)
view = QQuickWidget()
view.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
view.setSource(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1] / "src/media_center/ui/quick_carousel.qml")))
if view.status() == QQuickWidget.Status.Error:
    raise SystemExit("\n".join(str(e) for e in view.errors()))
root = view.rootObject()
root.setProperty("cards", [{"icon": icon, "name": name, "description": desc}
                           for icon, name, desc, _ in DEFAULT_APP_ITEMS])
root.move.connect(lambda delta: root.setProperty("selected", max(0, min(len(DEFAULT_APP_ITEMS) - 1, root.property("selected") + delta))))
root.reorder.connect(lambda: root.setProperty("reordering", not root.property("reordering")))
root.activate.connect(lambda index: print("Seleccionado", DEFAULT_APP_ITEMS[index][1], flush=True))
view.resize(1280, 330)
view.show()
raise SystemExit(app.exec())
