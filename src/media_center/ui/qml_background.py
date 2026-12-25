"""QQuickPaintedItem background and particle layer without QtWidgets."""

from __future__ import annotations

import math
from pathlib import Path
import random
import subprocess

from PySide6.QtCore import (
    Property,
    QElapsedTimer,
    QRectF,
    QSettings,
    QSize,
    QTimer,
    Qt,
    Signal,
    Slot,
)
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick import QQuickPaintedItem

from ..services.query import BackgroundQuery
from .accent import accent_color, accent_tint
from .prerender_particles import DEFAULT_PARTICLE_SCALE, PrerenderParticles, clamp_particle_scale


VALID_BACKGROUND_MODES = ("none", "particles", "image", "system", "particles_prerender")
_PARTICLE_MODES = ("particles", "particles_prerender")
_REGISTERED = False


def generate_particles(seed: int = 42, count: int = 75) -> list[tuple[float, float, float, float, float]]:
    rng = random.Random(seed)
    return [
        (rng.random(), rng.random(), rng.uniform(1, 3), rng.uniform(0.008, 0.025), rng.uniform(0, 6.28))
        for _ in range(count)
    ]


def read_system_wallpaper(previous: str | None) -> tuple[str, QImage] | None:
    try:
        result = subprocess.run(
            ["xfconf-query", "-c", "xfce4-desktop", "-lv"],
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
        )
        candidates = []
        for line in result.stdout.splitlines():
            parts = line.split(maxsplit=1)
            if len(parts) == 2 and parts[0].endswith(("/last-image", "/image-path")):
                candidates.append((parts[0], parts[1]))
        candidates.sort(key=lambda pair: ("monitor0" not in pair[0], not pair[0].endswith("/last-image"), pair[0]))
        path = next((value for _, value in candidates if Path(value).is_file()), "")
    except (OSError, subprocess.SubprocessError):
        path = ""
    if path != previous:
        return path, QImage(path) if path else QImage()
    return None


def prepare_blurred_wallpaper(image: QImage, width: int, height: int) -> QImage:
    if image.isNull() or width < 1 or height < 1:
        return QImage()
    target = QSize(width, height).scaled(1280, 720, Qt.AspectRatioMode.KeepAspectRatio)
    tw = max(1, target.width())
    th = max(1, target.height())
    scaled = image.scaled(
        QSize(tw, th),
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = max(0, (scaled.width() - tw) // 2)
    y = max(0, (scaled.height() - th) // 2)
    cropped = scaled.copy(x, y, tw, th)

    # Pure QtGui soft blur (two downscale/upscale passes, no QGraphicsScene).
    blurred = cropped
    for divisor in (6, 4):
        sw = max(1, round(tw / divisor))
        sh = max(1, round(th / divisor))
        down = blurred.scaled(
            sw,
            sh,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        blurred = down.scaled(
            tw,
            th,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    canvas = QImage(tw, th, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(QColor("#0b0e14"))
    painter = QPainter(canvas)
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(0, 0, blurred)
    finally:
        painter.end()
    return canvas


class WhaleBackgroundItem(QQuickPaintedItem):
    """Reusable QML background item supporting solid, particles, image, and system wallpaper."""

    modeChanged = Signal()
    imagePathChanged = Signal()
    accentColorChanged = Signal()
    particleScaleChanged = Signal()
    suspendedChanged = Signal()
    persistSettingsChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setOpaquePainting(True)

        self._mode = "none"
        self._image_path = ""
        self._accent_color = QColor(accent_color())
        self._particle_scale = DEFAULT_PARTICLE_SCALE
        self._suspended = False
        self._persist_settings = False

        self._image = QImage()
        self._cached = QImage()
        self._system_path = ""

        self._clock = QElapsedTimer()
        self._clock.start()
        self._particle_offset = 0
        self._particles = generate_particles()
        self._prerender = PrerenderParticles(self._particles)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

        self._system_timer = QTimer(self)
        self._system_timer.setInterval(10000)
        self._system_timer.timeout.connect(self.refreshSystem)

        self._wallpaper = BackgroundQuery(self)
        self._wallpaper.ready.connect(self._apply_wallpaper)

        self.visibleChanged.connect(self._on_visible_changed)

    # --- Properties ---

    def _get_mode(self) -> str:
        return self._mode

    def _set_mode(self, mode: str) -> None:
        normalized = mode if mode in VALID_BACKGROUND_MODES else "none"
        if normalized != self._mode:
            self.apply(normalized, self._image_path)

    mode = Property(str, _get_mode, _set_mode, notify=modeChanged)

    def _get_image_path(self) -> str:
        return self._image_path

    def _set_image_path(self, path: str) -> None:
        new_path = str(path or "")
        if new_path != self._image_path:
            self.apply(self._mode, new_path)

    imagePath = Property(str, _get_image_path, _set_image_path, notify=imagePathChanged)

    def _get_accent_color(self) -> QColor:
        return self._accent_color

    def _set_accent_color(self, color: QColor) -> None:
        chosen = QColor(color)
        if not chosen.isValid():
            chosen = QColor(accent_color())
        if chosen != self._accent_color:
            self._accent_color = chosen
            if self._mode == "particles_prerender":
                w = max(0, int(self.width()))
                h = max(0, int(self.height()))
                if w > 0 and h > 0:
                    self._prerender.advance(
                        self.particleElapsed(),
                        w,
                        h,
                        full_frame=True,
                        accent=self._accent_color,
                        scale=self._particle_scale,
                    )
            self.accentColorChanged.emit()
            self.update()

    accentColor = Property(QColor, _get_accent_color, _set_accent_color, notify=accentColorChanged)

    def _get_particle_scale(self) -> float:
        return self._particle_scale

    def _set_particle_scale(self, scale: float) -> None:
        clamped = clamp_particle_scale(scale)
        if abs(clamped - self._particle_scale) < 1e-6:
            return
        self._particle_scale = clamped
        if self._persist_settings:
            settings = QSettings("MediaCenter", "MediaCenterUI")
            settings.setValue("background/particle_scale", self._particle_scale)
            settings.sync()
        if self._mode == "particles_prerender":
            w = max(0, int(self.width()))
            h = max(0, int(self.height()))
            if w > 0 and h > 0:
                self._prerender.advance(
                    self.particleElapsed(),
                    w,
                    h,
                    full_frame=True,
                    accent=self._accent_color,
                    scale=self._particle_scale,
                )
        self.particleScaleChanged.emit()
        self.update()

    particleScale = Property(float, _get_particle_scale, _set_particle_scale, notify=particleScaleChanged)

    def _get_suspended(self) -> bool:
        return self._suspended

    def _set_suspended(self, suspended: bool) -> None:
        flag = bool(suspended)
        if flag == self._suspended:
            return
        if flag:
            self._particle_offset += self._clock.elapsed()
            self._suspended = True
            self._timer.stop()
            self._system_timer.stop()
        else:
            self._suspended = False
            self._clock.restart()
            if self._mode in _PARTICLE_MODES and self.isVisible():
                self._timer.start()
            elif self._mode == "system":
                self.refreshSystem()
                self._system_timer.start()
            self.update()
        self.suspendedChanged.emit()

    suspended = Property(bool, _get_suspended, _set_suspended, notify=suspendedChanged)

    def _get_persist_settings(self) -> bool:
        return self._persist_settings

    def _set_persist_settings(self, persist: bool) -> None:
        flag = bool(persist)
        if flag != self._persist_settings:
            self._persist_settings = flag
            self.persistSettingsChanged.emit()

    persistSettings = Property(bool, _get_persist_settings, _set_persist_settings, notify=persistSettingsChanged)

    # --- Slots / public API ---

    @Slot(str)
    @Slot(str, str)
    def apply(self, mode: str, path: str = "") -> None:
        normalized = mode if mode in VALID_BACKGROUND_MODES else "none"
        new_path = str(path or "")
        mode_changed = normalized != self._mode
        path_changed = new_path != self._image_path

        self._mode = normalized
        self._image_path = new_path

        if self._persist_settings:
            settings = QSettings("MediaCenter", "MediaCenterUI")
            settings.setValue("background/mode", self._mode)
            settings.setValue("background/image", self._image_path)

        self._timer.stop()
        self._timer.setInterval(50 if self._mode == "particles_prerender" else 33)
        self._system_timer.stop()

        if self._mode == "system":
            if not self._suspended:
                self.refreshSystem(force=True)
                self._system_timer.start()
        else:
            self._image = QImage(self._image_path) if self._mode == "image" and self._image_path else QImage()

        self._cached = QImage()

        if self._mode in _PARTICLE_MODES:
            self._particle_offset = 0
            self._clock.restart()
            self._prerender.reset()
            w = max(0, int(self.width()))
            h = max(0, int(self.height()))
            if self._mode == "particles_prerender" and w > 0 and h > 0:
                self._prerender.advance(
                    0,
                    w,
                    h,
                    full_frame=True,
                    accent=self._accent_color,
                    scale=self._particle_scale,
                )
            if not self._suspended and self.isVisible():
                self._timer.start()

        if mode_changed:
            self.modeChanged.emit()
        if path_changed:
            self.imagePathChanged.emit()
        self.update()

    @Slot()
    def loadFromSettings(self) -> None:
        settings = QSettings("MediaCenter", "MediaCenterUI")
        mode = str(settings.value("background/mode", "none") or "none")
        path = str(settings.value("background/image", "") or "")
        scale = clamp_particle_scale(settings.value("background/particle_scale", DEFAULT_PARTICLE_SCALE))
        scale_changed = abs(scale - self._particle_scale) >= 1e-6
        self._particle_scale = scale
        self.apply(mode, path)
        if scale_changed:
            self.particleScaleChanged.emit()

    @Slot()
    def suspendRendering(self) -> None:
        self._set_suspended(True)

    @Slot()
    def resumeRendering(self) -> None:
        self._set_suspended(False)

    @Slot()
    @Slot(bool)
    def refreshSystem(self, force: bool = False) -> None:
        previous = None if force else self._system_path
        self._wallpaper.request(lambda: read_system_wallpaper(previous), replace=force)

    def particleElapsed(self) -> int:
        return self._particle_offset + (0 if self._suspended else self._clock.elapsed())

    # --- Internal helpers ---

    def _apply_wallpaper(self, result) -> None:
        if self._mode == "system" and result is not None:
            self._system_path, self._image = result
            self._cached = QImage()
            self.update()

    def _on_visible_changed(self) -> None:
        if self._mode in _PARTICLE_MODES:
            if self.isVisible() and not self._suspended:
                if not self._timer.isActive():
                    self._timer.start()
            else:
                self._timer.stop()

    def _tick(self) -> None:
        if self._suspended or not self.isVisible():
            return
        w = int(self.width())
        h = int(self.height())
        if w < 1 or h < 1:
            return
        if self._mode == "particles_prerender":
            self._prerender.advance(
                self.particleElapsed(),
                w,
                h,
                full_frame=True,
                accent=self._accent_color,
                scale=self._particle_scale,
            )
        self.update()

    # --- QQuickPaintedItem overrides ---

    def geometryChange(self, newGeometry: QRectF, oldGeometry: QRectF) -> None:
        if newGeometry.size() != oldGeometry.size():
            self._cached = QImage()
        super().geometryChange(newGeometry, oldGeometry)
        self.update()

    def paint(self, painter: QPainter) -> None:
        rect = self.boundingRect()
        width = max(0, int(rect.width()))
        height = max(0, int(rect.height()))
        base = QColor("#05070b" if self._mode in _PARTICLE_MODES else "#0b0e14")
        painter.fillRect(rect, base)

        if width < 1 or height < 1:
            return

        if self._mode in ("image", "system") and not self._image.isNull():
            if self._cached.isNull():
                self._cached = prepare_blurred_wallpaper(self._image, width, height)
            if not self._cached.isNull():
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                painter.drawImage(rect, self._cached)
                painter.fillRect(rect, QColor(7, 10, 17, 175))
        elif self._mode == "particles_prerender":
            if not self._prerender.positions:
                self._prerender.advance(
                    self.particleElapsed(),
                    width,
                    height,
                    full_frame=True,
                    accent=self._accent_color,
                    scale=self._particle_scale,
                )
            self._prerender.paint(painter)
        elif self._mode == "particles":
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            t = self.particleElapsed() / 1000.0
            painter.setPen(Qt.PenStyle.NoPen)
            particle_color = accent_tint("#779ee4", self._accent_color)
            for x, y, radius, speed, phase in self._particles:
                xx = ((x + t * speed * 0.3) % 1.0) * width
                yy = ((y - t * speed) % 1.0) * height
                xx += math.sin(t * 0.5 + phase) * 9.0
                particle_color.setAlpha(90 + int(55 * math.sin(t + phase)))
                painter.setBrush(particle_color)
                diameter = radius * 2.0 * self._particle_scale
                painter.drawEllipse(QRectF(xx, yy, diameter, diameter))


def register_background_qml_types() -> None:
    global _REGISTERED
    if _REGISTERED:
        return
    qmlRegisterType(WhaleBackgroundItem, "Whale.Background", 1, 0, "WhaleBackgroundItem")
    _REGISTERED = True
