import math

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap, QRegion

from .accent import accent_tint


class PrerenderParticles:
    """Cached antialiased sprites with small dirty regions for animation."""
    def __init__(self, particles):
        self.particles = particles
        self.sprites = {}
        self.color = None
        self.previous = QRegion()
        self.positions = []
        self.next_color_check = 0

    def reset(self):
        self.previous = QRegion()
        self.positions = []
        self.next_color_check = 0

    def prepare(self, accent=None):
        color = accent_tint("#779ee4") if accent is None else accent_tint("#779ee4", accent)
        if self.color == color.name():
            return
        self.color = color.name()
        self.sprites.clear()
        for size in range(2, 7):
            for level in range(12):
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

    def advance(self, elapsed, width, height, *, full_frame=False, accent=None):
        if width < 1 or height < 1:
            return QRegion()
        if accent is not None:
            expected_color = accent_tint("#779ee4", accent).name()
            if self.color != expected_color or elapsed >= self.next_color_check:
                self.prepare(accent)
                self.next_color_check = elapsed + 1000
        elif elapsed >= self.next_color_check:
            self.prepare()
            self.next_color_check = elapsed + 1000
        dirty = QRegion()
        positions = []
        t = elapsed / 1000
        for x, y, radius, speed, phase in self.particles:
            xx = int(((x + t * speed * .3) % 1) * width + math.sin(t * .5 + phase) * 9)
            yy = int(((y - t * speed) % 1) * height)
            size = max(2, min(6, round(radius * 2)))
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
