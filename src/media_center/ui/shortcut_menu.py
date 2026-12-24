from PySide6.QtCore import Qt, Signal, QObject, QTimer, QMimeData, QByteArray, QEvent, QSettings
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PySide6.QtGui import QPainter, QRadialGradient, QColor, QPen
from PySide6.QtCore import QRectF
from .battery_indicator import BatteryIndicator
from .text_keyboard import TextKeyboard
from .accent import accent_tint, themed_stylesheet
from .responsive import scale_stylesheet


class ExternalKeyboard(TextKeyboard):
    typed = Signal(str)

    def __init__(self, scale=1):
        super().__init__(scale=scale)
        self.text.hide()

    def press_key(self, key):
        event = self.backend.press_key(key)
        if event.kind == "backspace":
            self.typed.emit("BackSpace")
        elif event.kind == "accept":
            self.typed.emit("Return")
            if QSettings("MediaCenter", "MediaCenterUI").value("keyboard/close_on_accept", False, type=bool):
                self.accepted.emit("")
        elif event.kind == "cancel":
            self.cancelled.emit()
        elif event.kind == "text":
            self.typed.emit(event.text)
        if event.rebuild:
            self.rebuild()


class FloatingKeyboard(QWidget):
    """Independent always-on-top floating keyboard window for external X11 apps."""

    typed = Signal(str)
    opened = Signal()
    closed = Signal()

    def __init__(self, scale=1):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.X11BypassWindowManagerHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("floatingKeyboard")
        self.scale = scale or 1
        self.screen_area = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 16)
        self.keyboard = ExternalKeyboard(self.scale)
        layout.addWidget(self.keyboard)
        self.keyboard.typed.connect(self.typed.emit)
        self.keyboard.accepted.connect(lambda _: self.close_keyboard())
        self.keyboard.cancelled.connect(self.close_keyboard)
        self.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setBrush(QColor(25, 33, 46, 255))
        painter.setPen(QPen(accent_tint("#536585"), 1))
        painter.drawRoundedRect(rect, 16, 16)
        painter.end()

    def show_keyboard(self, screen):
        self.screen_area = screen.availableGeometry()
        self.keyboard.begin("", "Teclado")
        self.position()
        self.show()
        self.raise_()
        self.grabKeyboard()
        self.opened.emit()

    def position(self):
        area = self.screen_area
        if area is None:
            return
        width = round(area.width() * .82)
        self.resize(width, min(round(area.height() * .65), self.sizeHint().height()))
        self.move(area.center().x() - self.width() // 2, area.bottom() - self.height() - 24)

    def hideEvent(self, event):
        if QWidget.keyboardGrabber() is self:
            self.releaseKeyboard()
        super().hideEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                backwards = (event.key() == Qt.Key.Key_Backtab
                             or event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.typed.emit("Shift+Tab" if backwards else "Tab")
                return True
        return super().event(event)

    def keyPressEvent(self, event):
        directions = {
            Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1),
        }
        key = event.key()
        if key in directions:
            self.move_focus(*directions[key])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate_focused()
        elif key == Qt.Key.Key_Escape:
            self.close_keyboard()
        else:
            super().keyPressEvent(event)

    def move_focus(self, dx, dy):
        self.keyboard.move_focus(dx, dy)

    def activate_focused(self):
        self.keyboard.activate_focused()

    def close_keyboard(self):
        was_visible = self.isVisible()
        self.hide()
        if was_visible:
            self.closed.emit()


class ShortcutMenu(QWidget):
    return_requested = Signal()
    closed = Signal()
    typed = Signal(str)
    keyboard_opened = Signal()
    keyboard_closed = Signal()

    def __init__(self, scale=1, *, require_choice=False):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.X11BypassWindowManagerHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("shortcutMenu")
        self.require_choice = require_choice
        self.pressed_choice = None
        self.menu_scale = scale * (1 + 0.25 * max(0, scale - 1))
        self.setStyleSheet(scale_stylesheet(themed_stylesheet("""

            QPushButton#shortcutChoice { background: rgba(57,68,84,163); color: #eef1f7;
                border: 2px solid #39465b; border-radius: 10px; padding: 10px 14px; font-size: 16px; }
            QPushButton#shortcutChoice[selected="true"] { background: #344968; border-color: #91adff; }
            QLabel#shortcutTitle { color: #eef1f7; font-size: 17px; font-weight: 600; }
        """), self.menu_scale, menu_text=True))
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(16, 16, 16, 16)
        self.title = QLabel("Media Center")
        self.title.setObjectName("shortcutTitle")
        self.header = QWidget()
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.addWidget(self.title)
        header_layout.addStretch(1)
        self.battery = BatteryIndicator()
        header_layout.addWidget(self.battery)
        self.layout.addWidget(self.header)
        self.buttons = []
        for label, action in (("Volver a Media Center", self.request_return),
                              ("Abrir teclado", self.open_keyboard)):
            button = QPushButton(label)
            button.setObjectName("shortcutChoice")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(action)
            self.layout.addWidget(button)
            self.buttons.append(button)
        self.keyboard_window = FloatingKeyboard(scale)
        self.keyboard = self.keyboard_window.keyboard
        self.keyboard_window.typed.connect(self.typed.emit)
        self.keyboard_window.opened.connect(self.keyboard_opened.emit)
        self.keyboard_window.closed.connect(self._on_keyboard_closed)
        self.index = 0
        self.in_keyboard = False
        self._screen = None
        self.hide()

    def _on_keyboard_closed(self):
        self.in_keyboard = False
        self.keyboard_closed.emit()
        self.closed.emit()

    def is_open(self):
        return self.isVisible() or self.keyboard_window.isVisible()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        gradient = QRadialGradient(rect.topLeft() + rect.center() * 0.15, max(rect.width(), rect.height()) * 1.2)
        top = accent_tint("#354662")
        middle = accent_tint("#202b3d")
        top.setAlpha(166)
        middle.setAlpha(166)
        gradient.setColorAt(0, top)
        gradient.setColorAt(0.45, middle)
        gradient.setColorAt(1, QColor(17, 23, 34, 166))
        painter.setBrush(QColor(57, 68, 84, 163))
        painter.setPen(QPen(accent_tint("#536585"), 1))
        painter.drawRoundedRect(rect, 16, 16)
        painter.end()

    def show_menu(self, screen):
        margin = round(16 * self.menu_scale)
        self.layout.setContentsMargins(margin, margin, margin, margin)
        self._screen = screen
        self.screen_area = screen.availableGeometry()
        self.in_keyboard = False
        self.index = 0
        self.pressed_choice = None
        self.keyboard_window.hide()
        self.header.show()
        for b in self.buttons:
            b.show()
        self.mark()
        self.position()
        self.show()
        self.raise_()
        self.grabKeyboard()
        if self.require_choice:
            self.grabMouse()

    def closeEvent(self, event):
        self.keyboard_window.close()
        super().closeEvent(event)

    def hideEvent(self, event):
        if QWidget.keyboardGrabber() is self:
            self.releaseKeyboard()
        if QWidget.mouseGrabber() is self:
            self.releaseMouse()
        super().hideEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.KeyPress and self.in_keyboard:
            return self.keyboard_window.event(event)
        return super().event(event)

    def keyPressEvent(self, event):
        directions = {
            Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1),
        }
        key = event.key()
        if key in directions:
            self.move_focus(*directions[key])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate_focused()
        elif key == Qt.Key.Key_Escape:
            self.cancel()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if QWidget.mouseGrabber() is self and event.button() == Qt.MouseButton.LeftButton:
            self.pressed_choice = self.childAt(event.position().toPoint())
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if QWidget.mouseGrabber() is self and event.button() == Qt.MouseButton.LeftButton:
            choice = self.childAt(event.position().toPoint())
            if choice in self.buttons and choice is self.pressed_choice:
                choice.click()
            self.pressed_choice = None
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def position(self):
        if self.in_keyboard:
            self.keyboard_window.position()
            return
        area = self.screen_area
        self.adjustSize()
        self.resize(max(round(320 * self.menu_scale), self.width()), self.height())
        self.move(area.right() - self.width() - 20, area.bottom() - self.height() - 20)

    def open_keyboard(self):
        if QWidget.mouseGrabber() is self:
            self.releaseMouse()
        if QWidget.keyboardGrabber() is self:
            self.releaseKeyboard()
        self.in_keyboard = True
        self.hide()
        screen = self._screen or self.screen() or QApplication.primaryScreen()
        self.keyboard_window.show_keyboard(screen)

    def mark(self):
        for i, button in enumerate(self.buttons):
            button.setProperty("selected", i == self.index)
            button.style().unpolish(button)
            button.style().polish(button)

    def move_focus(self, dx, dy):
        if self.in_keyboard:
            self.keyboard_window.move_focus(dx, dy)
        else:
            self.index = max(0, min(1, self.index + (dy or dx)))
            self.mark()

    def activate_focused(self):
        if self.in_keyboard:
            self.keyboard_window.activate_focused()
        else:
            self.buttons[self.index].click()

    def close_panel(self):
        if self.in_keyboard or self.keyboard_window.isVisible():
            self.keyboard_window.close_keyboard()
            return
        self.hide()
        self.closed.emit()

    def cancel(self):
        if self.in_keyboard or not self.require_choice:
            self.close_panel()

    def request_return(self):
        self.close_panel()
        self.return_requested.emit()


class ExternalTextSender(QObject):
    """Paste Unicode into the focused external application without taking focus."""

    def __init__(self, desktop_provider, parent=None):
        super().__init__(parent)
        self.desktop_provider = desktop_provider
        self.keyboard_panel = None
        self.queue = []
        self.saved = None
        self.last = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.send_next)
        self.restore_timer = QTimer(self)
        self.restore_timer.setSingleShot(True)
        self.restore_timer.timeout.connect(self.restore)

    def send(self, value):
        self.queue.append(value)
        if not self.timer.isActive():
            self.send_next()

    def send_next(self):
        desktop = self.desktop_provider()
        if not self.queue or not desktop:
            self.queue.clear()
            return
        value = self.queue.pop(0)
        panel = self.keyboard_panel
        grab_target = getattr(panel, "keyboard_window", panel) if panel is not None else None
        grabbed = grab_target is not None and QWidget.keyboardGrabber() is grab_target
        if grabbed:
            grab_target.releaseKeyboard()
            QApplication.sync()
        try:
            if value in ("BackSpace", "Return", "Tab", "Shift+Tab"):
                desktop.key("Tab" if value == "Shift+Tab" else value, shift=value == "Shift+Tab")
            else:
                clipboard = QApplication.clipboard()
                if self.saved is None:
                    mime = clipboard.mimeData()
                    self.saved = {fmt: bytes(mime.data(fmt)) for fmt in mime.formats()} if mime else {}
                clipboard.setText(value)
                self.last = value
                desktop.paste()
                self.restore_timer.start(700)
            if grabbed:
                # Dispatch the synthetic keys before grabbing input again.
                desktop.sync()
        finally:
            if grabbed and grab_target.isVisible() and panel.in_keyboard:
                grab_target.grabKeyboard()
        self.timer.start(80)

    def restore(self):
        if self.saved is None:
            return
        clipboard = QApplication.clipboard()
        if clipboard.text() == self.last:
            mime = QMimeData()
            for fmt, data in self.saved.items():
                mime.setData(fmt, QByteArray(data))
            clipboard.setMimeData(mime)
        self.saved = self.last = None
