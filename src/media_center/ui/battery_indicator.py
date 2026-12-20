from PySide6.QtCore import Qt, QRectF, QSize
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


class BatteryIndicator(QWidget):
    """Reusable controller battery display. None means unavailable."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.level = None
        self.setFixedSize(self.sizeHint())
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def sizeHint(self):
        return QSize(82, 22)

    def set_level(self, level):
        self.level = None if level is None else max(0, min(100, int(level)))
        self.setAccessibleName("Batería desconocida" if self.level is None else f"Batería {self.level}%")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#8996aa" if self.level is None else
                       "#ef6262" if self.level <= 20 else
                       "#e9b64d" if self.level <= 50 else "#69d69b")
        body = QRectF(1, 5, 28, 12)
        p.setPen(QPen(color, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(body, 3, 3)
        p.fillRect(QRectF(30, 8, 2, 6), color)
        if self.level:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(3, 7, 24 * self.level / 100, 8), 1.5, 1.5)
        p.setPen(color)
        p.drawText(QRectF(37, 0, 45, 22), Qt.AlignmentFlag.AlignVCenter,
                   "—" if self.level is None else f"{self.level}%")
