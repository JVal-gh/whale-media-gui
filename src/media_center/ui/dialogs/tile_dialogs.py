"""Legacy file explorer and tile manager dialogs extracted from main_window.py."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)


class FileExplorerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Elegir ejecutable")
        self.current = Path.home()
        self.layout = QVBoxLayout(self)
        self.path_label = QLabel()
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.layout.addWidget(self.path_label)
        self.layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        for text, callback in (
            ("Abrir", self.open_selected),
            ("Elegir archivo", self.choose_selected),
            ("Cancelar", self.reject),
        ):
            button = QPushButton(text)
            button.clicked.connect(callback)
            row.addWidget(button)
        self.layout.addLayout(row)
        self.list.itemActivated.connect(lambda _item: self.open_selected())
        self.refresh()
        self.showFullScreen()

    def refresh(self):
        self.path_label.setText(str(self.current))
        self.list.clear()
        try:
            entries = sorted(self.current.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            entries = []
        if self.current.parent != self.current:
            self.list.addItem("📁 ..")
        for path in entries:
            if path.name.startswith("."):
                continue
            self.list.addItem(("📁 " if path.is_dir() else "▸ ") + path.name)
        self.list.setCurrentRow(0)

    def selected_path(self):
        item = self.list.currentItem()
        if not item:
            return None
        name = item.text()[2:]
        return self.current.parent if name == ".." else self.current / name

    def open_selected(self):
        path = self.selected_path()
        if path and path.is_dir():
            self.current = path
            self.refresh()
        elif path:
            self.accept()

    def choose_selected(self):
        path = self.selected_path()
        if path and path.is_file():
            self.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.open_selected()
        elif event.key() == Qt.Key.Key_Backspace:
            self.current = self.current.parent
            self.refresh()
        elif event.key() == Qt.Key.Key_Escape:
            self.reject()
        else:
            super().keyPressEvent(event)


class TileManagerDialog(QDialog):
    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.items = [dict(x) for x in items]
        self.setWindowTitle("Gestionar tiles")
        self.setStyleSheet(parent.styleSheet())
        self.setWindowModality(Qt.WindowModality.WindowModal)
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout.addWidget(self.list, 1)
        self.background_check = QCheckBox("Mantener Media Center de fondo")
        layout.addWidget(self.background_check)
        self.list.currentRowChanged.connect(self._select_background)
        self.background_check.toggled.connect(self._save_background)
        row = QHBoxLayout()
        layout.addLayout(row)
        for text, method in (
            ("Añadir", self.add_tile),
            ("Editar", self.edit_tile),
            ("Eliminar", self.delete_tile),
            ("Guardar", self.accept),
            ("Cancelar", self.reject),
        ):
            button = QPushButton(text)
            button.clicked.connect(method)
            row.addWidget(button)
        self.refresh()
        self.showFullScreen()

    def _select_background(self, index):
        self.background_check.blockSignals(True)
        self.background_check.setEnabled(0 <= index < len(self.items))
        item = self.items[index] if 0 <= index < len(self.items) else {}
        self.background_check.setChecked(item.get("background", item.get("value") == "moonlight"))
        self.background_check.blockSignals(False)

    def _save_background(self, checked):
        index = self.list.currentRow()
        if 0 <= index < len(self.items):
            self.items[index]["background"] = checked

    def refresh(self):
        self.list.clear()
        for t in self.items:
            self.list.addItem(f"{t['icon']}  {t['name']}  ·  {t['type']}")
        if self.items:
            self.list.setCurrentRow(min(self.list.currentRow(), len(self.items) - 1))

    def make_tile(self, existing=None):
        old = existing or {}
        name, ok = QInputDialog.getText(self, "Tile", "Nombre:", text=old.get("name", ""))
        if not ok or not name.strip():
            return None
        desc, ok = QInputDialog.getText(self, "Tile", "Descripción:", text=old.get("description", ""))
        if not ok:
            return None
        icon, ok = QInputDialog.getText(self, "Tile", "Icono o símbolo:", text=old.get("icon", "▣"))
        if not ok:
            return None
        choices = ["Comando", "Ejecutable"]
        kind, ok = QInputDialog.getItem(self, "Acción", "Definir apertura:", choices, 0, False)
        if not ok:
            return None
        value = old.get("value", "")
        if kind == "Ejecutable":
            explorer = FileExplorerDialog(self)
            if explorer.exec() != QDialog.DialogCode.Accepted:
                return None
            p = explorer.selected_path()
            if not p or not p.is_file():
                return None
            value = str(p)
            typ = "executable"
        else:
            value, ok = QInputDialog.getText(self, "Comando", "Comando y argumentos:", text=value)
            if not ok or not value.strip():
                return None
            typ = "command"
        return {
            "id": old.get("id", f"custom-{uuid4().hex}"),
            "name": name.strip(),
            "description": desc.strip(),
            "icon": icon.strip(),
            "type": typ,
            "value": value.strip(),
            "background": old.get("background", False),
        }

    def add_tile(self):
        item = self.make_tile()
        if item:
            self.items.append(item)
            self.refresh()

    def edit_tile(self):
        i = self.list.currentRow()
        if i >= 0:
            item = self.make_tile(self.items[i])
            if item:
                self.items[i] = item
                self.refresh()

    def delete_tile(self):
        i = self.list.currentRow()
        if i >= 0:
            self.items.pop(i)
            self.refresh()

    def move_focus(self, dx, dy):
        i = self.list.currentRow()
        if dx or dy:
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, i + (1 if (dx > 0 or dy > 0) else -1))))

    def activate_focused(self):
        self.edit_tile()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.edit_tile()
        elif event.key() == Qt.Key.Key_Escape:
            self.reject()
        else:
            super().keyPressEvent(event)
