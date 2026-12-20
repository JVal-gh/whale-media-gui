#!/usr/bin/env python3
"""Standalone SSD monitor configuration editor."""
import json
import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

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
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle("Media Center · SSD")
        self.resize(620, 340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)
        title = QLabel("Volumen de automontaje")
        title.setObjectName("title")
        layout.addWidget(title)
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
        self.apply_button = QPushButton("Aplicar al sistema")
        self.apply_button.clicked.connect(self.apply)
        layout.addWidget(self.apply_button)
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

    def save(self):
        data = self.values()
        if not data:
            return
        name, _ = QFileDialog.getSaveFileName(self, "Exportar", "media-ssd-monitor.json", "JSON (*.json)")
        if name:
            try:
                Path(name).write_text(json.dumps(data, indent=2) + "\n")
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


def setup_style(app):
    from media_center.i18n import InterfaceLanguage
    from media_center.ui.accent import themed_stylesheet
    app.interface_language = InterfaceLanguage(app)
    if STYLE.exists():
        app.setStyleSheet(themed_stylesheet(STYLE.read_text() + """
            QLabel { color: #dce2ed; }
            QComboBox { color: #eef1f7; background: #252f43;
                border: 2px solid #3a4353; border-radius: 12px; padding: 10px; }
            QComboBox QAbstractItemView { color: #eef1f7; background: #1b2432;
                border: 2px solid #52617a; selection-background-color: #394d70;
                selection-color: #ffffff; outline: 0; }
            QComboBox QAbstractItemView::item { min-height: 32px; padding: 6px; }
            QComboBox QAbstractItemView::item:selected { background: #394d70; color: #ffffff; }
            QMessageBox { background: #1b2432; color: #eef1f7; }
            QMessageBox QLabel { background: transparent; color: #eef1f7; }
            QMessageBox QPushButton { background: #252f43; color: #ffffff;
                border: 2px solid #91adff; border-radius: 10px; padding: 8px 18px; }
        """))


if __name__ == "__main__":
    from media_center.ui.graphics import graphics_startup
    with graphics_startup() as renderer:
        app = QApplication(sys.argv)
        app.setProperty("renderer", renderer)
        setup_style(app)
        window = Configurator()
        window.show()
    sys.exit(app.exec())
