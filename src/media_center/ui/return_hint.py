from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QLabel

from .accent import accent_tint
from .controller_symbols import controller_chord
from .responsive import scale_stylesheet


class ReturnHint(QLabel):
    base_style = "background: transparent; color: #e4eaff; border: 0px; padding: 10px 16px; font-size: 15px;"

    def __init__(self, text=""):
        super().__init__(text)
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus |
                            Qt.WindowType.WindowTransparentForInput | Qt.WindowType.X11BypassWindowManagerHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_display_scale(self, scale: float) -> None:
        hint_scale = scale * (1 + 0.2 * max(0, scale - 1))
        self.icon_size = round(18 * hint_scale)
        self.setStyleSheet(scale_stylesheet(self.base_style, hint_scale))

    def controller_chord(self) -> str:
        return controller_chord(self.icon_size)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        shape = QPainterPath()
        shape.addRoundedRect(rect, 12, 12)
        gradient = QRadialGradient(rect.left() + rect.width() * .15,
                                   rect.top(), max(rect.width(), rect.height()) * 1.2)
        gradient.setColorAt(0, accent_tint("#354662"))
        gradient.setColorAt(.45, accent_tint("#202b3d"))
        gradient.setColorAt(1, QColor("#111722"))
        painter.fillPath(shape, gradient)
        painter.setPen(QPen(accent_tint("#536585"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(shape)
        painter.end()
        super().paintEvent(event)


class DesktopReturnHint(ReturnHint):
    def __init__(self, screen, scale, language):
        super().__init__()
        self.setWindowTitle("Whale shortcut hint")
        self.set_display_scale(scale)
        self.screen_target = screen
        self.caption = "Return to Media Center" if language == "en" else "Volver al Media Center"
        self.keyboard_available = False
        self.gamepad_available = False
        self.last_gamepad = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.collapse)
        self.animation = QPropertyAnimation(self, b"geometry", self)
        self.animation.setDuration(450)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.setWindowOpacity(.5)

    def reveal(self, *, expanded=False):
        if not (self.keyboard_available or self.gamepad_available):
            return
        if expanded:
            shortcuts = []
            if self.gamepad_available:
                shortcuts.append(self.controller_chord())
            if self.keyboard_available:
                shortcuts.append("Ctrl + Alt + M")
            self.setText(" / ".join(shortcuts) + "   ·   " + self.caption)
            self.adjustSize()
            area = self.screen_target.availableGeometry()
            self.move(area.right() - self.width() - 24, area.center().y() - self.height() // 2)
            self.timer.start(3000)
        else:
            self.collapse(animate=False)
        self.show()
        self.raise_()

    def set_input(self, gamepad):
        if self.last_gamepad != gamepad:
            self.last_gamepad = gamepad
            if self.isVisible() and not self.timer.isActive():
                self.collapse()

    def collapse(self, *, animate=True):
        self.setText(self.controller_chord() if self.gamepad_available and (
            self.last_gamepad or not self.keyboard_available) else "Ctrl + Alt + M")
        size = self.sizeHint()
        area = self.screen_target.availableGeometry()
        target = QRect(area.right() - size.width() - 16, area.bottom() - size.height() - 16,
                       size.width(), size.height())
        self.animation.stop()
        if animate and self.isVisible():
            self.animation.setStartValue(self.geometry())
            self.animation.setEndValue(target)
            self.animation.start()
        else:
            self.setGeometry(target)
        if self.isVisible():
            self.raise_()

    def hideEvent(self, event):
        self.timer.stop()
        self.animation.stop()
        super().hideEvent(event)
