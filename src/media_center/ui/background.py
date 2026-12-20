import math
import random
import subprocess
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QElapsedTimer, QSettings, QRectF
from PySide6.QtGui import QPainter, QColor, QImage, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QLabel, QListWidget, QPushButton,
                               QFileDialog, QGraphicsScene, QGraphicsPixmapItem,
                               QGraphicsBlurEffect)


class BackgroundSurface(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = QSettings("MediaCenter", "MediaCenterUI")
        self.mode = self.settings.value("background/mode", "none")
        self.path = self.settings.value("background/image", "")
        self.image = QImage()
        self.cached = QImage()
        self.clock = QElapsedTimer()
        self.clock.start()
        rng = random.Random(42)
        self.particles = [(rng.random(), rng.random(), rng.uniform(1, 3),
                           rng.uniform(.008, .025), rng.uniform(0, 6.28)) for _ in range(75)]
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.update)
        self.system_timer = QTimer(self)
        self.system_timer.setInterval(10000)
        self.system_timer.timeout.connect(self.refresh_system)
        self.system_path = ""
        self.apply(self.mode, self.path)

    def apply(self, mode, path=""):
        self.mode = mode if mode in ("none", "particles", "image", "system") else "none"
        self.path = path
        self.settings.setValue("background/mode", self.mode)
        self.settings.setValue("background/image", path)
        self.timer.stop()
        self.system_timer.stop()
        if self.mode == "system":
            self.refresh_system(force=True)
            self.system_timer.start()
        else:
            self.image = QImage(path) if self.mode == "image" and path else QImage()
        self.cached = QImage()
        if self.mode == "particles":
            self.clock.restart()
            self.timer.start()
        self.update()

    def refresh_system(self, force=False):
        try:
            result = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-lv"],
                                    capture_output=True, text=True, timeout=1, check=False)
            candidates = []
            for line in result.stdout.splitlines():
                parts = line.split(maxsplit=1)
                if len(parts) == 2 and parts[0].endswith(("/last-image", "/image-path")):
                    candidates.append((parts[0], parts[1]))
            # Prefer the primary XFCE monitor entry when several are configured.
            candidates.sort(key=lambda pair: ("monitor0" not in pair[0], not pair[0].endswith("/last-image"), pair[0]))
            path = next((v for _, v in candidates if Path(v).is_file()), "")
        except (OSError, subprocess.SubprocessError):
            path = ""
        if force or path != self.system_path:
            self.system_path = path
            self.image = QImage(path) if path else QImage()
            self.cached = QImage()
            self.update()

    def resizeEvent(self, event):
        self.cached = QImage()
        super().resizeEvent(event)

    def prepare_image(self):
        if self.image.isNull() or self.width() < 1 or self.height() < 1:
            return
        size = self.size().scaled(1280, 720, Qt.AspectRatioMode.KeepAspectRatio)
        image = self.image.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                  Qt.TransformationMode.SmoothTransformation)
        x = (image.width() - size.width()) // 2
        y = (image.height() - size.height()) // 2
        image = image.copy(x, y, size.width(), size.height())
        scene = QGraphicsScene()
        item = QGraphicsPixmapItem(QPixmap.fromImage(image))
        effect = QGraphicsBlurEffect()
        effect.setBlurRadius(12)
        item.setGraphicsEffect(effect)
        scene.addItem(item)
        scene.setSceneRect(QRectF(0, 0, image.width(), image.height()))
        self.cached = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
        self.cached.fill(QColor("#0b0e14"))
        painter = QPainter(self.cached)
        scene.render(painter, QRectF(self.cached.rect()), scene.sceneRect())
        painter.end()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0b0e14" if self.mode != "particles" else "#05070b"))
        if self.mode in ("image", "system") and not self.image.isNull():
            if self.cached.isNull():
                self.prepare_image()
            if not self.cached.isNull():
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawImage(self.rect(), self.cached)
                p.fillRect(self.rect(), QColor(7, 10, 17, 175))
        elif self.mode == "particles":
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            t = self.clock.elapsed() / 1000
            p.setPen(Qt.PenStyle.NoPen)
            for x, y, radius, speed, phase in self.particles:
                xx = ((x + t * speed * .3) % 1) * self.width()
                yy = ((y - t * speed) % 1) * self.height()
                xx += math.sin(t * .5 + phase) * 9
                p.setBrush(QColor(119, 158, 228, 90 + int(55 * math.sin(t + phase))))
                p.drawEllipse(QRectF(xx, yy, radius * 2, radius * 2))
        p.end()


class BackgroundSettings(QWidget):
    def __init__(self, host, surface):
        super().__init__()
        self.host, self.surface = host, surface
        self.focus_index = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        title = QLabel("Fondo")
        title.setObjectName("title")
        layout.addWidget(title)
        subtitle = QLabel("Selecciona la apariencia del fondo")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)
        self.modes = QListWidget()
        self.modes.addItems(["Sin fondo", "Partículas", "Imagen", "Fondo del sistema"])
        self.modes.setCurrentRow(["none", "particles", "image", "system"].index(surface.mode))
        self.modes.currentRowChanged.connect(self.change_mode)
        layout.addWidget(self.modes)
        self.path_label = QLabel(surface.path or "Sin imagen seleccionada")
        self.path_label.setObjectName("subtitle")
        self.path_label.setWordWrap(True)
        layout.addWidget(self.path_label)
        self.browse = QPushButton("Elegir imagen")
        self.browse.clicked.connect(self.choose_image)
        self.path_button = QPushButton("Escribir ruta")
        self.path_button.clicked.connect(self.type_path)
        layout.addWidget(self.browse)
        layout.addWidget(self.path_button)
        layout.addStretch(1)
        hint = QLabel("◀ ▶ ▲ ▼ / NAVEGAR    ·    A / ACEPTAR    ·    B / VOLVER")
        hint.setObjectName("hint")
        layout.addWidget(hint)

    def change_mode(self, row):
        if row >= 0:
            self.surface.apply(("none", "particles", "image", "system")[row], self.surface.path)

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Elegir imagen", str(Path.home()),
                                              "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path:
            self.set_image(path)

    def type_path(self):
        self.host.open_text_keyboard(self.surface.path, "Ruta de imagen", self.set_image)

    def set_image(self, path):
        if QImage(path).isNull():
            self.path_label.setText("No se pudo abrir la imagen")
            return
        self.path_label.setText(path)
        self.modes.setCurrentRow(2)
        self.surface.apply("image", path)

    def move_focus(self, dx, dy):
        if self.focus_index == 0 and dy and 0 <= self.modes.currentRow() + dy < self.modes.count():
            self.modes.setCurrentRow(self.modes.currentRow() + dy)
        elif dx or dy:
            self.focus_index = max(0, min(2, self.focus_index + (1 if (dx or dy) > 0 else -1)))
        (self.modes, self.browse, self.path_button)[self.focus_index].setFocus()

    def activate(self):
        if self.focus_index == 1:
            self.choose_image()
        elif self.focus_index == 2:
            self.type_path()
        elif self.modes.currentRow() == 2 and not self.surface.path:
            self.type_path()
