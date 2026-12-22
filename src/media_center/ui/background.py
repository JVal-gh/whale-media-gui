import math
import random
import subprocess
from pathlib import Path
from ..services.query import BackgroundQuery
from .accent import accent_color, accent_tint
from PySide6.QtCore import Qt, QTimer, QElapsedTimer, QSettings, QRectF, QEvent, QPropertyAnimation, QEasingCurve, QVariantAnimation
from PySide6.QtGui import QPainter, QColor, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
                               QStackedWidget, QListWidget, QGraphicsScene, QGraphicsPixmapItem,
                               QGraphicsBlurEffect)
from .prerender_particles import PrerenderParticles
from .graphics import opengl_widget


def particle_layer(surface):
    if not str(QApplication.instance().property("renderer")).startswith("OpenGL"):
        return None
    try:
        QOpenGLWidget = opengl_widget()
    except (ImportError, OSError):
        return None

    class ParticleLayer(QOpenGLWidget):
        def paintGL(self):
            painter = QPainter(self)
            try:
                surface.paint_background(painter)
            finally:
                painter.end()

    layer = ParticleLayer(surface)
    layer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    layer.setGeometry(surface.rect())
    layer.lower()
    return layer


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
        self.particle_offset = 0
        self.suspended = False
        rng = random.Random(42)
        self.particles = [(rng.random(), rng.random(), rng.uniform(1, 3),
                           rng.uniform(.008, .025), rng.uniform(0, 6.28)) for _ in range(75)]
        self.prerender = PrerenderParticles(self.particles)
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)
        self.system_timer = QTimer(self)
        self.system_timer.setInterval(10000)
        self.system_timer.timeout.connect(self.refresh_system)
        self.system_path = ""
        self._wallpaper = BackgroundQuery(self)
        self._wallpaper.ready.connect(self._apply_wallpaper)
        self.gl_layer = particle_layer(self)
        self.apply(self.mode, self.path)

    def apply(self, mode, path=""):
        self.mode = mode if mode in ("none", "particles", "image", "system", "particles_prerender") else "none"
        self.path = path
        self.settings.setValue("background/mode", self.mode)
        self.settings.setValue("background/image", path)
        self.timer.stop()
        self.timer.setInterval(50 if self.mode == "particles_prerender" else 33)
        self.system_timer.stop()
        if self.mode == "system":
            self.refresh_system(force=True)
            self.system_timer.start()
        else:
            self.image = QImage(path) if self.mode == "image" and path else QImage()
        self.cached = QImage()
        if self.gl_layer is not None:
            self.gl_layer.setVisible(self.mode in ("particles", "particles_prerender"))
            self.gl_layer.lower()
            self.gl_layer.update()
        if self.mode in ("particles", "particles_prerender"):
            self.particle_offset = 0
            self.clock.restart()
            self.prerender.reset()
            if self.mode == "particles_prerender":
                self.prerender.advance(0, self.width(), self.height(), full_frame=self.gl_layer is not None)
            if not self.suspended:
                self.timer.start()
        self.update()

    def particle_elapsed(self):
        return self.particle_offset + (0 if self.suspended else self.clock.elapsed())

    def suspend_rendering(self):
        if self.suspended:
            return
        self.particle_offset += self.clock.elapsed()
        self.suspended = True
        self.timer.stop()
        self.system_timer.stop()

    def resume_rendering(self):
        if not self.suspended:
            return
        self.suspended = False
        self.clock.restart()
        if self.mode in ("particles", "particles_prerender"):
            self.timer.start()
        elif self.mode == "system":
            self.refresh_system()
            self.system_timer.start()
        self.update()

    def _tick(self):
        if self.suspended or not self.isVisible() or self.window().isMinimized():
            return
        if self.gl_layer is not None and not self.gl_layer.isValid():
            self.gl_layer.hide()
            self.gl_layer.deleteLater()
            self.gl_layer = None
            self.update()
        if self.gl_layer is not None:
            if self.mode == "particles_prerender":
                self.prerender.advance(self.particle_elapsed(), self.width(), self.height(), full_frame=True)
            self.gl_layer.update()
            return
        if self.mode != "particles_prerender":
            self.update()
            return
        region = self.prerender.advance(self.particle_elapsed(), self.width(), self.height())
        self.update(region)

    def showEvent(self, event):
        super().showEvent(event)
        self.window().installEventFilter(self)
        if self.mode == "particles_prerender" and not self.suspended and not self.timer.isActive():
            self.timer.start()

    def hideEvent(self, event):
        if self.mode == "particles_prerender":
            self.timer.stop()
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        if watched is self.window() and self.mode == "particles_prerender" and not self.suspended:
            if event.type() == QEvent.Type.WindowDeactivate:
                self.timer.stop()
            elif event.type() == QEvent.Type.WindowActivate and self.isVisible():
                self.timer.start()
        return super().eventFilter(watched, event)

    def refresh_system(self, force=False):
        previous = None if force else self.system_path
        self._wallpaper.request(lambda: BackgroundSurface._read_wallpaper(previous), replace=force)

    @staticmethod
    def _read_wallpaper(previous):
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
        if path != previous:
            return path, QImage(path) if path else QImage()
        return None

    def _apply_wallpaper(self, result):
        if self.mode == "system" and result is not None:
            self.system_path, self.image = result
            self.cached = QImage()
            self.update()

    def resizeEvent(self, event):
        self.cached = QImage()
        if self.gl_layer is not None:
            self.gl_layer.setGeometry(self.rect())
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
        if self.gl_layer is not None and not self.gl_layer.isHidden():
            return
        p = QPainter(self)
        try:
            self.paint_background(p)
        finally:
            p.end()

    def paint_background(self, p):
        p.fillRect(self.rect(), QColor("#05070b" if self.mode in ("particles", "particles_prerender") else "#0b0e14"))
        if self.mode in ("image", "system") and not self.image.isNull():
            if self.cached.isNull():
                self.prepare_image()
            if not self.cached.isNull():
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawImage(self.rect(), self.cached)
                p.fillRect(self.rect(), QColor(7, 10, 17, 175))
        elif self.mode == "particles_prerender":
            self.prerender.paint(p)
        elif self.mode == "particles":
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            t = self.particle_elapsed() / 1000
            p.setPen(Qt.PenStyle.NoPen)
            particle_color = accent_tint("#779ee4")
            for x, y, radius, speed, phase in self.particles:
                xx = ((x + t * speed * .3) % 1) * self.width()
                yy = ((y - t * speed) % 1) * self.height()
                xx += math.sin(t * .5 + phase) * 9
                particle_color.setAlpha(90 + int(55 * math.sin(t + phase)))
                p.setBrush(particle_color)
                p.drawEllipse(QRectF(xx, yy, radius * 2, radius * 2))


class BackgroundSettings(QWidget):
    def __init__(self, host, surface):
        super().__init__()
        self.host, self.surface = host, surface
        self.mode_ids = ("none", "particles", "image", "system", "particles_prerender")
        self.mode_index = 0
        self.focus_index = 0
        self.image_expanded = False
        self.browsing = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages)
        self.settings_page = QWidget()
        self.pages.addWidget(self.settings_page)
        layout = QVBoxLayout(self.settings_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        path = QLabel("MEDIA  /  OPCIONES  /  INTERFAZ  /  FONDO")
        path.setObjectName("eyebrow")
        layout.addWidget(path)
        title = QLabel("Fondo")
        title.setObjectName("title")
        layout.addWidget(title)
        subtitle = QLabel("Selecciona la apariencia del fondo")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)
        self.mode_frame = QFrame()
        self.mode_frame.setObjectName("backgroundModeBlock")
        grid = QGridLayout(self.mode_frame)
        grid.setContentsMargins(12, 12, 12, 12)
        grid.setSpacing(12)
        self.modes = []
        for i, name in enumerate(("Sin fondo", "Partículas", "Imagen", "Fondo del sistema", "Partículas prerender")):
            button = QPushButton(name)
            button.setMinimumHeight(72)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda checked=False, index=i: self.select_mode(index))
            self.modes.append(button)
            grid.addWidget(button, i // 2, i % 2)
        layout.addWidget(self.mode_frame)
        self.image_controls = QWidget()
        image_layout = QVBoxLayout(self.image_controls)
        image_layout.setContentsMargins(0, 0, 0, 0)
        self.path_label = QLabel(surface.path or "Sin imagen seleccionada")
        self.path_label.setObjectName("subtitle")
        self.path_label.setWordWrap(True)
        image_layout.addWidget(self.path_label)
        self.browse = QPushButton("Elegir imagen")
        self.browse.clicked.connect(lambda: self.activate_image_control(5))
        self.path_button = QPushButton("Escribir ruta")
        self.path_button.clicked.connect(lambda: self.activate_image_control(6))
        self.browse.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.path_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row = QHBoxLayout()
        row.addWidget(self.browse)
        row.addWidget(self.path_button)
        row.addStretch(1)
        image_layout.addLayout(row)
        layout.addWidget(self.image_controls)
        self.expand_animation = QPropertyAnimation(self.image_controls, b"maximumHeight", self)
        self.expand_animation.setDuration(260)
        self.expand_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.expand_animation.finished.connect(self.finish_expansion)
        self.flash_index = -1
        self.flash_amount = 0.0
        self.flash = QVariantAnimation(self)
        self.flash.setDuration(450)
        self.flash.setStartValue(1.0)
        self.flash.setKeyValueAt(0.25, 1.0)
        self.flash.setEndValue(0.0)
        self.flash.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.flash.valueChanged.connect(self.update_flash)
        self.flash.finished.connect(self.finish_flash)
        layout.addStretch(1)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        layout.addWidget(self.hint)
        self.make_browser()
        self.open_settings()

    def open_settings(self):
        self.flash.stop()
        self.flash_index = -1
        self.flash_amount = 0.0
        self.mode_index = self.mode_ids.index(self.surface.mode)
        self.focus_index = self.mode_index
        self.image_expanded = self.surface.mode == "image"
        self.expand_animation.stop()
        self.image_controls.setMaximumHeight(16777215)
        self.image_controls.setVisible(self.image_expanded)
        self.browsing = False
        self.pages.setCurrentWidget(self.settings_page)
        self.path_label.setText(self.surface.path or "Sin imagen seleccionada")
        self.refresh_focus()

    def refresh_focus(self):
        controls = [*self.modes, self.browse, self.path_button]
        accent = accent_color()
        self.mode_frame.setStyleSheet(
            "QFrame#backgroundModeBlock { background: transparent; border: 0px; }"
        )
        for i, button in enumerate(controls):
            selected = i == self.focus_index
            button.setProperty("selected", selected)
            if i < len(self.modes):
                self.style_mode(i)
            elif selected:
                button.setStyleSheet(f"QPushButton {{ border: 3px solid {accent}; background: #303e54; color: white; border-radius: 12px; }}")
            else:
                button.setStyleSheet("")
        self.hint.setText("◀ ▶ ▲ ▼ / NAVEGAR    ·    A / SELECCIONAR    ·    B / VOLVER")

    def style_mode(self, index):
        button = self.modes[index]
        focused = index == self.focus_index
        active = index == self.mode_index
        if not focused and not active and index != self.flash_index:
            button.setStyleSheet("")
            return
        amount = self.flash_amount if index == self.flash_index else 0.0
        def blend(base, gold):
            a, b = QColor(base), QColor(gold)
            return QColor(*(round(x + (y - x) * amount) for x, y in
                            zip((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue())))).name()
        border = blend(accent_color(), "#ffd36b")
        background = blend("#303e54" if focused else "#283445", "#55401b")
        button.setStyleSheet(f"QPushButton {{ border: {3 if focused else 2}px solid {border}; "
                             f"background: {background}; color: white; border-radius: 12px; }}")

    def update_flash(self, value):
        self.flash_amount = float(value)
        if self.flash_index >= 0:
            self.style_mode(self.flash_index)

    def finish_flash(self):
        index = self.flash_index
        self.flash_index = -1
        self.flash_amount = 0.0
        if index >= 0:
            self.style_mode(index)

    def confirm_flash(self, index):
        self.flash.stop()
        self.flash_index = index
        self.flash_amount = 1.0
        self.refresh_focus()
        self.flash.start()

    def set_expanded(self, expanded):
        if self.image_expanded == expanded:
            return
        self.image_expanded = expanded
        animation = self.expand_animation
        animation.stop()
        start = self.image_controls.height() if self.image_controls.isVisible() else 0
        self.image_controls.setMaximumHeight(16777215)
        end = self.image_controls.sizeHint().height() if expanded else 0
        self.image_controls.setMaximumHeight(start)
        self.image_controls.show()
        animation.setStartValue(start)
        animation.setEndValue(max(1, end) if expanded else 0)
        animation.start()

    def finish_expansion(self):
        if self.image_expanded:
            self.image_controls.setMaximumHeight(16777215)
        else:
            self.image_controls.hide()

    def select_mode(self, index):
        self.mode_index = index
        self.focus_index = index
        expanded = self.mode_ids[index] == "image"
        self.set_expanded(expanded)
        if not expanded or self.surface.path:
            self.surface.apply(self.mode_ids[index], self.surface.path)
        if expanded:
            self.focus_index = 5
        self.confirm_flash(index)

    def cancel_edit(self):
        if self.browsing:
            self.close_browser()
            return True
        if self.focus_index >= 5:
            self.focus_index = 2
            self.set_expanded(False)
            self.refresh_focus()
            return True
        return False

    def choose_image(self):
        self.directory = Path(self.surface.path).parent if self.surface.path else Path.home()
        if not self.directory.is_dir():
            self.directory = Path.home()
        self.browsing = True
        self.browser_focus = -1
        self.refresh_files()
        self.pages.setCurrentWidget(self.browser_page)
        self.mark_browser()

    def make_browser(self):
        self.browser_page = QWidget()
        self.pages.addWidget(self.browser_page)
        layout = QVBoxLayout(self.browser_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        for text, name in (("MEDIA  /  OPCIONES  /  INTERFAZ  /  FONDO  /  IMAGEN", "eyebrow"),
                           ("Elegir imagen", "title")):
            label = QLabel(text)
            label.setObjectName(name)
            layout.addWidget(label)
        self.directory_label = QLabel()
        self.directory_label.setObjectName("subtitle")
        self.directory_label.setWordWrap(True)
        layout.addWidget(self.directory_label)
        self.files = QListWidget()
        layout.addWidget(self.files, 1)
        self.files.itemDoubleClicked.connect(lambda _: self.open_browser_item())
        row = QHBoxLayout()
        self.browser_buttons = []
        for text, callback in (("Subir", lambda: self.change_directory(self.directory.parent)),
                               ("Inicio", lambda: self.change_directory(Path.home())),
                               ("Raíz", lambda: self.change_directory(Path("/"))),
                               ("Volver", self.close_browser)):
            button = QPushButton(text)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(callback)
            row.addWidget(button)
            self.browser_buttons.append(button)
        row.addStretch(1)
        layout.addLayout(row)
        hint = QLabel("◀ ▶ ▲ ▼ / NAVEGAR    ·    A / ABRIR O ELEGIR    ·    B / VOLVER")
        hint.setObjectName("hint")
        layout.addWidget(hint)

    def refresh_files(self):
        self.directory_label.setText(str(self.directory))
        self.files.clear()
        self.file_paths = []
        if self.directory.parent != self.directory:
            self.file_paths.append(self.directory.parent)
            self.files.addItem("▣  ..")
        try:
            entries = sorted(self.directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            for path in entries:
                if path.name.startswith("."):
                    continue
                if not path.is_dir() and path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                    continue
                self.file_paths.append(path)
                self.files.addItem(("▣  " if path.is_dir() else "▸  ") + path.name)
        except OSError:
            self.directory_label.setText(f"{self.directory} · Carpeta inaccesible")
        self.files.setCurrentRow(0)

    def change_directory(self, directory):
        self.directory = directory
        self.browser_focus = -1
        self.refresh_files()
        self.mark_browser()

    def mark_browser(self):
        accent = accent_color()
        self.files.setStyleSheet(
            f"QListWidget {{ border: 2px solid {accent}; border-radius: 12px; color: white; }}"
            if self.browser_focus == -1 else "")
        for i, button in enumerate(self.browser_buttons):
            button.setStyleSheet(f"QPushButton {{ border: 3px solid {accent}; color: white; }}" if i == self.browser_focus else "")

    def open_browser_item(self):
        index = self.files.currentRow()
        if not 0 <= index < len(self.file_paths):
            return
        path = self.file_paths[index]
        if path.is_dir():
            self.change_directory(path)
        else:
            self.set_image(str(path))
            if self.surface.mode == "image" and self.surface.path == str(path):
                self.close_browser()

    def close_browser(self):
        self.browsing = False
        self.pages.setCurrentWidget(self.settings_page)
        self.focus_index = 5
        self.refresh_focus()

    def type_path(self):
        self.host.open_text_keyboard(self.surface.path, "Ruta de imagen", self.set_image)

    def set_image(self, path):
        if QImage(path).isNull():
            self.path_label.setText("No se pudo abrir la imagen")
            return
        self.path_label.setText(path)
        self.mode_index = 2
        self.surface.apply("image", path)
        self.refresh_focus()

    def activate_image_control(self, index):
        self.focus_index = index
        self.refresh_focus()
        if index == 5:
            self.choose_image()
        else:
            self.type_path()

    def move_focus(self, dx, dy):
        if self.browsing:
            if self.browser_focus == -1:
                row = self.files.currentRow()
                if dy > 0 and row >= self.files.count() - 1:
                    self.browser_focus = 0
                elif dy:
                    self.files.setCurrentRow(max(0, min(self.files.count() - 1, row + dy)))
                elif dx:
                    self.browser_focus = 0
            elif dy < 0:
                self.browser_focus = -1
            elif dx:
                self.browser_focus = max(0, min(len(self.browser_buttons) - 1, self.browser_focus + dx))
            self.mark_browser()
            return
        positions = [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0)]
        if self.image_expanded:
            positions.extend([(3, 0), (3, 1)])
        row, col = positions[self.focus_index]
        if dx:
            target = (row, col + (1 if dx > 0 else -1))
            if target in positions:
                self.focus_index = positions.index(target)
        elif dy:
            target_row = row + (1 if dy > 0 else -1)
            candidates = [(abs(c - col), i) for i, (r, c) in enumerate(positions) if r == target_row]
            if candidates:
                self.focus_index = min(candidates)[1]
        self.refresh_focus()

    def activate(self):
        if self.browsing:
            if self.browser_focus == -1:
                self.open_browser_item()
            else:
                self.browser_buttons[self.browser_focus].click()
        elif self.focus_index < len(self.modes):
            self.select_mode(self.focus_index)
        else:
            self.activate_image_control(self.focus_index)
