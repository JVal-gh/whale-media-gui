#!/usr/bin/env python3
"""Standalone SSD monitor configuration editor."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from PySide6.QtCore import Qt, QTimer

from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)
from media_center.handoff import take_controller_permission
from media_center.input.controller import Controller
from media_center.ui.text_keyboard import TextKeyboard
from media_center.ui.responsive import scale_stylesheet

STYLE = Path(__file__).resolve().parents[1] / "ui/theme/style.qss"


def devices():
    result = subprocess.run(
        ["lsblk", "--json", "--paths", "--output", "NAME,TYPE,FSTYPE,UUID,SIZE,LABEL"],
        capture_output=True, text=True, check=True, timeout=5,
    )
    def walk(items):
        for item in items:
            if item.get("uuid") and item.get("fstype") and item["fstype"] not in ("swap", "crypto_LUKS", "LVM2_member"):
                yield item
            yield from walk(item.get("children", []))
    return list(walk(json.loads(result.stdout)["blockdevices"]))


class Configurator(QWidget):
    def __init__(self, scale=1.0, *, fullscreen=False):
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle("Media Center · SSD")
        self.scale = scale
        self.resize(round(620 * scale), round(340 * scale))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)
        title = QLabel("Volumen de automontaje")
        title.setObjectName("title")
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        layout.addLayout(heading)
        subtitle = QLabel("Selecciona un volumen y configura su montaje automático.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)
        form = QFormLayout()
        self.disk = QComboBox()
        self.uuid = QLineEdit()
        self.mount = QLineEdit("/mnt/media")
        form.addRow("Volumen", self.disk)
        form.addRow("UUID", self.uuid)
        form.addRow("Ruta de montaje", self.mount)
        layout.addLayout(form)
        refresh = QPushButton("Actualizar dispositivos")
        refresh.clicked.connect(self.refresh)
        layout.addWidget(refresh)
        save = QPushButton("Exportar configuración JSON")
        save.clicked.connect(self.save)
        layout.addWidget(save)
        self.save_button = save
        self.apply_button = QPushButton("Aplicar al sistema")
        self.apply_button.clicked.connect(self.apply)
        layout.addWidget(self.apply_button)
        self.controls = [self.disk, self.uuid, self.mount, refresh, save, self.apply_button]
        if fullscreen:
            back = QPushButton("Volver")
            back.clicked.connect(self.close)
            heading.addWidget(back)
            self.controls.append(back)
        self.focus_index = 0
        self.keyboard_dialog = None
        self.keyboard = None
        self.hint = QLabel("▲ ▼ / ELEGIR    ·    A / ABRIR    ·    B / VOLVER")
        self.hint.setObjectName("hint")
        layout.addWidget(self.hint)
        self.disk.currentIndexChanged.connect(self.select)
        self.refresh()
        config = Path("/etc/media-ssd-monitor.json")
        if config.exists():
            try:
                data = json.loads(config.read_text())
                self.uuid.setText(data["uuid"])
                self.mount.setText(data["mountpoint"])
            except (OSError, ValueError, KeyError):
                pass
        self.controller = Controller(self, capture_allowed=take_controller_permission(os.environ))
        self.controller.move.connect(self.move_focus)
        self.controller.activate.connect(self.activate_focused)
        self.controller.back.connect(self.go_back)
        self.controller.keyboard_delete.connect(lambda: self.keyboard.press_key("Borrar") if self.keyboard else None)
        self.controller.keyboard_accept.connect(lambda: self.keyboard.press_key("Aceptar") if self.keyboard else None)
        QTimer.singleShot(0, self.controller.acquire)
        self.controls[0].setFocus()

    def move_focus(self, dx, dy):
        modal = QApplication.activeModalWidget()
        if isinstance(modal, QMessageBox):
            buttons = modal.buttons()
            if buttons:
                current = next((i for i, button in enumerate(buttons) if button.hasFocus()), 0)
                buttons[max(0, min(len(buttons) - 1, current + (dx or dy)))].setFocus()
            return
        if self.keyboard_dialog is not None:
            self.keyboard.move_focus(dx, dy)
            return
        if self.disk.view().isVisible():
            self.disk.setCurrentIndex(max(0, min(self.disk.count() - 1,
                                                  self.disk.currentIndex() + (dy or dx))))
            return
        self.focus_index = max(0, min(len(self.controls) - 1, self.focus_index + (dy or dx)))
        self.controls[self.focus_index].setFocus(Qt.FocusReason.OtherFocusReason)

    def activate_focused(self):
        modal = QApplication.activeModalWidget()
        if isinstance(modal, QMessageBox):
            focused = next((button for button in modal.buttons() if button.hasFocus()), None)
            (focused or modal.defaultButton() or modal.buttons()[0]).click()
            return
        if self.keyboard_dialog is not None:
            self.keyboard.activate_focused()
        elif self.disk.view().isVisible():
            self.disk.hidePopup()
        else:
            control = self.controls[self.focus_index]
            if control is self.disk:
                self.disk.showPopup()
            elif isinstance(control, QLineEdit):
                self.open_keyboard(control)
            elif control is self.save_button:
                self.save(default=True)
            else:
                control.click()

    def go_back(self):
        modal = QApplication.activeModalWidget()
        if isinstance(modal, QMessageBox):
            modal.reject()
        elif self.keyboard_dialog is not None:
            self.close_keyboard(False)
        elif self.disk.view().isVisible():
            self.disk.hidePopup()
        else:
            self.close()

    def open_keyboard(self, field):
        dialog = QDialog(self)
        dialog.setWindowTitle(field.placeholderText() or "Editar texto")
        dialog.setObjectName("root")
        dialog.setModal(False)
        keyboard = TextKeyboard(scale=self.scale)
        body = QVBoxLayout(dialog)
        body.setContentsMargins(20, 16, 20, 16)
        body.addWidget(keyboard)
        keyboard.accepted.connect(lambda text: self.close_keyboard(True, text))
        keyboard.cancelled.connect(lambda: self.close_keyboard(False))
        self.keyboard_dialog, self.keyboard = dialog, keyboard
        self.edit_field = field
        self.controller.keyboard_active = True
        dialog.resize(min(round(1200 * self.scale), self.screen().availableGeometry().width() - 60),
                      dialog.sizeHint().height())
        keyboard.begin(field.text(), field.accessibleName() or "Editar texto")
        dialog.show()
        dialog.raise_()

    def close_keyboard(self, accepted, text=""):
        if self.keyboard_dialog is None:
            return
        if accepted:
            self.edit_field.setText(text)
        self.keyboard_dialog.close()
        self.keyboard_dialog.deleteLater()
        self.keyboard_dialog = self.keyboard = None
        self.controller.keyboard_active = False
        self.activateWindow()
        self.edit_field.setFocus(Qt.FocusReason.OtherFocusReason)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.move_focus(0, -1 if event.key() == Qt.Key.Key_Up else 1)
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.activate_focused()
        elif event.key() == Qt.Key.Key_Escape:
            self.go_back()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self.controller.close()
        super().closeEvent(event)

    def refresh(self):
        self.disk.clear()
        try:
            for disk in devices():
                label = f"{disk['name']} · {disk.get('label') or disk['fstype']} · {disk['size']}"
                self.disk.addItem(label, disk["uuid"])
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            QMessageBox.warning(self, "Dispositivos", str(exc))

    def select(self):
        self.uuid.setText(self.disk.currentData() or "")

    def values(self):
        uuid, mount = self.uuid.text().strip(), self.mount.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,127}", uuid):
            QMessageBox.warning(self, "UUID", "Introduce un UUID válido.")
            return None
        if not re.fullmatch(r"/mnt/[A-Za-z0-9_-]+", mount):
            QMessageBox.warning(self, "Ruta", "Usa una ruta como /mnt/media.")
            return None
        return {"uuid": uuid, "mountpoint": mount}

    def save(self, default=False):
        data = self.values()
        if not data:
            return
        if default:
            directory = Path.home() / "Documents"
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / "media-ssd-monitor.json"
            index = 2
            while target.exists():
                target = directory / f"media-ssd-monitor-{index}.json"
                index += 1
            name = str(target)
        else:
            name, _ = QFileDialog.getSaveFileName(self, "Exportar", "media-ssd-monitor.json", "JSON (*.json)")
        if name:
            try:
                Path(name).write_text(json.dumps(data, indent=2) + "\n")
                self.hint.setText(f"Exportado: {name}")
            except OSError as exc:
                QMessageBox.warning(self, "Guardar", str(exc))

    def apply(self):
        data = self.values()
        if not data:
            return
        helper = "/usr/local/libexec/media-ssd-configure"
        if not Path(helper).is_file():
            QMessageBox.warning(self, "SSD", "Instala primero el asistente administrativo según el README.")
            return
        if QMessageBox.question(self, "SSD", "¿Aplicar esta configuración al sistema?") != QMessageBox.StandardButton.Yes:
            return
        try:
            subprocess.Popen([
                "xfce4-terminal", "--disable-server", "--hold", "--execute",
                "sh", "-c",
                'printf %s "$1" | sudo /usr/local/libexec/media-ssd-configure; '
                'result=$?; echo; echo "Código de salida: $result"; exit "$result"',
                "ssd-configure", json.dumps(data),
            ], start_new_session=True)
        except OSError as exc:
            QMessageBox.warning(self, "SSD", str(exc))


def setup_style(app, scale=1.0):
    from media_center.i18n import InterfaceLanguage
    from media_center.ui.accent import themed_stylesheet
    app.interface_language = InterfaceLanguage(app)
    if STYLE.exists():
        app.setStyleSheet(scale_stylesheet(themed_stylesheet(STYLE.read_text(encoding="utf-8") + """
            QLabel { color: #dce2ed; }
            QComboBox { color: #eef1f7; background: #252f43;
                border: 2px solid #3a4353; border-radius: 12px; padding: 10px; }
            QComboBox:focus { border: 2px solid #91adff; background: #303e59; }
            QComboBox QAbstractItemView { color: #eef1f7; background: #1b2432;
                border: 2px solid #52617a; selection-background-color: #394d70;
                selection-color: #ffffff; outline: 0; }
            QComboBox QAbstractItemView::item { min-height: 32px; padding: 6px; }
            QComboBox QAbstractItemView::item:selected { background: #394d70; color: #ffffff; }
            QMessageBox { background: #1b2432; color: #eef1f7; }
            QMessageBox QLabel { background: transparent; color: #eef1f7; }
            QMessageBox QPushButton { background: #252f43; color: #ffffff;
                border: 2px solid #91adff; border-radius: 10px; padding: 8px 18px; }
        """), scale))


if __name__ == "__main__":
    from media_center.ui.graphics import graphics_startup
    with graphics_startup() as renderer:
        fullscreen = "--fullscreen" in sys.argv[1:]
        app = QApplication([arg for arg in sys.argv if arg != "--fullscreen"])
        app.setProperty("renderer", renderer)
        geometry = app.primaryScreen().geometry()
        scale = max(0.75, min(2.0, geometry.width() / 1920, geometry.height() / 1080))
        setup_style(app, scale)
        window = Configurator(scale, fullscreen=fullscreen)
        if fullscreen:
            window.showFullScreen()
        else:
            window.show()
    sys.exit(app.exec())
