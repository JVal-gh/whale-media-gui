from PySide6.QtCore import Qt, QEasingCurve, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget


class FadeCurtain(QWidget):
    """Paint a fade above Qt Widgets without nesting graphics effects."""

    finished = Signal()

    def __init__(self, parent, *, closing=False):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.alpha = 0
        self.color = QColor(Qt.GlobalColor.black) if closing else QColor(11, 14, 20)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(180 if closing else 420)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.setStartValue(0 if closing else 255)
        self.animation.setEndValue(255 if closing else 0)
        self.animation.valueChanged.connect(self.set_alpha)
        self.animation.finished.connect(self._finish_close_fade if closing else self.hide)
        self.hide()

    def set_alpha(self, value):
        self.alpha = int(value)
        self.update()

    def start(self):
        self.animation.stop()
        self.setGeometry(self.parentWidget().rect())
        self.set_alpha(self.animation.startValue())
        self.show()
        self.raise_()
        self.animation.start()

    def _finish_close_fade(self) -> None:
        # Paint the fully opaque frame while the top-level window still exists.
        self.repaint()
        # Submit the final backing-store update before the window is closed.
        QGuiApplication.sync()
        # Leave the opaque frame exposed across compositor refreshes.
        QTimer.singleShot(50, self, self.finished.emit)

    def paintEvent(self, event):
        painter = QPainter(self)
        self.color.setAlpha(self.alpha)
        painter.fillRect(self.rect(), self.color)
        painter.end()


def fade_in_widget(page):
    if page is None:
        return
    if not hasattr(page, "_fade_curtain"):
        page._fade_curtain = FadeCurtain(page)
    page._fade_curtain.start()


def enable_page_fades(stack):
    stack.currentChanged.connect(lambda index: fade_in_widget(stack.widget(index)))
