from PySide6.QtCore import Qt, QEasingCurve, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class FadeCurtain(QWidget):
    """Fade the background layer away without nesting Qt graphics effects."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.alpha = 0
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(420)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.valueChanged.connect(self.set_alpha)
        self.animation.finished.connect(self.hide)
        self.hide()

    def set_alpha(self, value):
        self.alpha = int(value)
        self.update()

    def start(self):
        self.animation.stop()
        self.setGeometry(self.parentWidget().rect())
        self.alpha = 255
        self.show()
        self.raise_()
        self.animation.setStartValue(255)
        self.animation.setEndValue(0)
        self.animation.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(11, 14, 20, self.alpha))
        painter.end()


def fade_in_widget(page):
    if page is None:
        return
    if not hasattr(page, "_fade_curtain"):
        page._fade_curtain = FadeCurtain(page)
    page._fade_curtain.start()


def enable_page_fades(stack):
    stack.currentChanged.connect(lambda index: fade_in_widget(stack.widget(index)))
