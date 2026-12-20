from PySide6.QtCore import QObject, QEvent
from PySide6.QtGui import QPainterPath, QRegion
from PySide6.QtWidgets import QPushButton, QToolButton, QMenu


class RoundedControls(QObject):
    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Show, QEvent.Type.Resize) and isinstance(obj, (QPushButton, QToolButton, QMenu)):
            radius = 14 if isinstance(obj, (QToolButton, QMenu)) else 12
            path = QPainterPath()
            path.addRoundedRect(obj.rect(), radius, radius)
            obj.setMask(QRegion(path.toFillPolygon().toPolygon()))
        return super().eventFilter(obj, event)
