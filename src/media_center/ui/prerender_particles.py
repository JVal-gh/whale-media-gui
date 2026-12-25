import math

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap, QRegion

from .accent import accent_tint

MIN_PARTICLE_SCALE = 0.5
MAX_PARTICLE_SCALE = 5.0
DEFAULT_PARTICLE_SCALE = 1.0


def clamp_particle_scale(scale: float | None) -> float:
    try:
        value = float(DEFAULT_PARTICLE_SCALE if scale is None else scale)
    except (TypeError, ValueError):
        value = DEFAULT_PARTICLE_SCALE
    if not math.isfinite(value):
        value = DEFAULT_PARTICLE_SCALE
    return max(MIN_PARTICLE_SCALE, min(MAX_PARTICLE_SCALE, value))


class PrerenderParticles:
    """Cached antialiased sprites with small dirty regions for animation."""
    def __init__(self, particles):
        self.particles = particles
        self.sprites = {}
        self.color = None
        self.scale = DEFAULT_PARTICLE_SCALE
        self.previous = QRegion()
        self.positions = []
        self.next_color_check = 0

    def reset(self):
        self.previous = QRegion()
        self.positions = []
        self.next_color_check = 0

    @staticmethod
    def _size_bounds(scale: float) -> tuple[int, int]:
        min_size = max(1, round(2 * scale))
        max_size = max(min_size, round(6 * scale))
        return min_size, max_size

    def iter_prepare(self, accent=None, scale=None):
        """Yield (done, total) while rebuilding sprites in place without creating files."""
        color = accent_tint("#779ee4") if accent is None else accent_tint("#779ee4", accent)
        target_scale = clamp_particle_scale(self.scale if scale is None else scale)
        if self.color == color.name() and abs(self.scale - target_scale) < 1e-6 and self.sprites:
            yield 1, 1
            return
        min_size, max_size = self._size_bounds(target_scale)
        sizes = range(min_size, max_size + 1)
        levels = range(12)
        total = max(1, len(sizes) * len(levels))
        self.color = color.name()
        self.scale = target_scale
        self.sprites.clear()
        done = 0
        for size in sizes:
            for level in levels:
                pixmap = QPixmap(size + 2, size + 2)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(Qt.PenStyle.NoPen)
                shade = QColor(color)
                shade.setAlpha(35 + round(level * 110 / 11))
                painter.setBrush(shade)
                painter.drawEllipse(QRectF(1, 1, size, size))
                painter.end()
                self.sprites[size, level] = pixmap
                done += 1
                yield done, total

    def prepare(self, accent=None, scale=None, progress_callback=None):
        for done, total in self.iter_prepare(accent=accent, scale=scale):
            if progress_callback is not None:
                progress_callback(done, total)

    def advance(self, elapsed, width, height, *, full_frame=False, accent=None, scale=None):
        if width < 1 or height < 1:
            return QRegion()
        target_scale = clamp_particle_scale(self.scale if scale is None else scale)
        scale_changed = abs(self.scale - target_scale) >= 1e-6
        if accent is not None:
            expected_color = accent_tint("#779ee4", accent).name()
            if self.color != expected_color or scale_changed or not self.sprites or elapsed >= self.next_color_check:
                self.prepare(accent, scale=target_scale)
                self.next_color_check = elapsed + 1000
        elif scale_changed or not self.sprites or elapsed >= self.next_color_check:
            self.prepare(scale=target_scale)
            self.next_color_check = elapsed + 1000
        min_size, max_size = self._size_bounds(self.scale)
        dirty = QRegion()
        positions = []
        t = elapsed / 1000
        for x, y, radius, speed, phase in self.particles:
            xx = int(((x + t * speed * .3) % 1) * width + math.sin(t * .5 + phase) * 9)
            yy = int(((y - t * speed) % 1) * height)
            size = max(min_size, min(max_size, round(radius * 2 * self.scale)))
            alpha = 90 + int(55 * math.sin(t + phase))
            level = max(0, min(11, round((alpha - 35) / 10)))
            sprite = self.sprites[size, level]
            rect = QRect(xx - 1, yy - 1, sprite.width(), sprite.height())
            positions.append((rect, sprite))
            if not full_frame:
                dirty |= QRegion(rect)
        self.positions = positions
        if full_frame:
            return
        current = QRegion(dirty)
        dirty |= self.previous
        self.previous = current
        return dirty

    def paint(self, painter):
        # QWidget already clips drawing to the dirty region.
        for rect, sprite in self.positions:
            painter.drawPixmap(rect.topLeft(), sprite)
