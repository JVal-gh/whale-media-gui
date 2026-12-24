from PySide6.QtCore import Qt, Signal, QEvent, QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLineEdit,
                               QPushButton, QLabel, QFrame, QGraphicsOpacityEffect, QSizePolicy)
import re
from .controller_symbols import keyboard_shortcuts, button_icon
from .accent import themed_stylesheet
from .keyboard_backend import KeyboardBackend


class TextKeyboard(QWidget):
    """Console-style text entry, shared by all Media Center pages."""

    accepted = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None, scale=1.0):
        super().__init__(parent)
        self.setObjectName("consoleKeyboard")
        scale = max(.75, min(2, scale or 1))
        self.scale = scale
        style = """
            QWidget#consoleKeyboard { background: transparent; }
            QLabel#hint { background: transparent; color: #c3cee2; font-size: 15px; padding: 4px; }
            QLabel#title { background: transparent; color: #f1f5ff; font-size: 20px; font-weight: 600; }
            QLineEdit#keyboardText { background: #394454; color: #f1f5ff;
                border: 2px solid #536585; border-radius: 10px; padding: 14px; font-size: 24px; }
            QPushButton#keyboardKey { background: #394454; color: #eef1f7;
                border: 2px solid #39465b; border-radius: 10px; padding: 10px 4px; font-size: 17px; }
            QPushButton#keyboardKey[selected="true"] { background: #344968;
                border: 2px solid #91adff; color: white; }
            QPushButton#keyboardKey[actionKey="true"] { background: #394454; color: #eef1f7; }
            QPushButton#keyboardKey[actionKey="true"][selected="true"] { background: #344968; border-color: #91adff; }
            QPushButton#keyboardKey[primary="true"] { background: #3756e8; color: white; border-color: #6984ff; }
            QPushButton#keyboardKey[primary="true"][selected="true"] { background: #4567ff; border: 2px solid #b8c9ff; }
        """
        self.setStyleSheet(re.sub(r"(\d+)px", lambda m: f"{round(int(m.group(1))*scale)}px", themed_stylesheet(style)))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(round(12*scale))
        self.title = QLabel()
        self.title.setObjectName("title")
        self.title.hide()
        layout.addWidget(self.title)
        self.text = QLineEdit()
        self.text.setObjectName("keyboardText")
        self.text.installEventFilter(self)
        layout.addWidget(self.text)
        self.grid = QGridLayout()
        self.grid.setSpacing(round(8*scale))
        for column in range(25):
            self.grid.setColumnStretch(column, 1)
        layout.addLayout(self.grid)
        self.hint = QLabel("◀ ▶ ▲ ▼ / NAVEGAR    ·    " + button_icon("a") + " / ACEPTAR    ·    " + button_icon("b") + " / CANCELAR")
        self.hint.setObjectName("hint")
        legend = QHBoxLayout()
        legend.addWidget(self.hint)
        legend.addStretch(1)
        self.shortcut_hint = QLabel(keyboard_shortcuts())
        self.shortcut_hint.setObjectName("hint")
        self.shortcut_hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        legend.addWidget(self.shortcut_hint)
        layout.addLayout(legend)
        self.keys = []
        self.rows = []
        self.backend = KeyboardBackend()
        self.rebuild()
        self.text.returnPressed.connect(lambda: self.accepted.emit(self.text.text()))

    @property
    def upper(self):
        return self.backend.upper

    @upper.setter
    def upper(self, value):
        self.backend.upper = bool(value)

    @property
    def symbols(self):
        return self.backend.symbols

    @symbols.setter
    def symbols(self, value):
        self.backend.symbols = bool(value)

    @property
    def symbol_page(self):
        return self.backend.symbol_page

    @symbol_page.setter
    def symbol_page(self, value):
        self.backend.symbol_page = int(value)

    @property
    def row(self):
        return self.backend.row

    @row.setter
    def row(self, value):
        self.backend.row = int(value)

    @property
    def column(self):
        return self.backend.column

    @column.setter
    def column(self, value):
        self.backend.column = int(value)

    def rebuild(self):
        for button in self.keys:
            self.grid.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.keys = []
        self.rows = []
        self.backend.rebuild()
        self.grid.setSpacing(max(4, round(6*self.scale)))
        spec_to_button = {}
        for spec in self.backend.specs:
            button = self.add_key(spec.key, spec.row, spec.col, spec.row_span, spec.col_span, display=spec.display)
            spec_to_button[spec] = button
        for focus_row in self.backend.focus_rows:
            self.rows.append([(spec_to_button[spec], spec.center_x) for spec in focus_row])
        self.mark()

    def add_key(self, label, row, column, height, width, *, display=None):
        button = QPushButton(("⌫" if label == "Borrar" else label) if display is None else display)
        button.setAccessibleName(label)
        button.setProperty("actionKey", label in ("Borrar", "Cancelar"))
        button.setObjectName("keyboardKey")
        if height > 1:
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setProperty("primary", label == "Aceptar")
        button.clicked.connect(lambda checked=False, k=label: self.press_key(k))
        self.grid.addWidget(button, row, column, height, width)
        self.keys.append(button)
        return button
    def begin(self, value="", title=""):
        self.title.setText(title)
        self.title.setVisible(bool(title) and title.strip().casefold() != "teclado")
        self.text.setText(value)
        self.text.setCursorPosition(len(value))
        self.backend.reset()
        self.rebuild()
        self.text.setFocus()

    def mark(self):
        selected = self.rows[self.row][self.column][0] if self.rows else None
        for button in self.keys:
            active = button is selected
            if button.property("selected") != active:
                button.setProperty("selected", active)
                button.style().unpolish(button)
                button.style().polish(button)
    def move_focus(self, dx, dy):
        self.backend.move_focus(dx, dy)
        self.mark()

    def activate_focused(self):
        self.rows[self.row][self.column][0].click()

    def press_key(self, key):
        event = self.backend.press_key(key)
        if event.kind == "accept":
            self.accepted.emit(self.text.text())
        elif event.kind == "cancel":
            self.cancelled.emit()
        elif event.kind == "backspace":
            self.text.backspace()
        elif event.kind == "text":
            self.text.insert(event.text)
        if event.rebuild:
            self.rebuild()

    def eventFilter(self, watched, event):
        if watched is self.text and event.type() == QEvent.Type.KeyPress:
            directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                          Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
            if event.key() in directions:
                self.move_focus(*directions[event.key()])
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.cancelled.emit()
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class KeyboardOverlay(QWidget):
    """Floating keyboard hosted over the current Media Center page."""

    accepted = Signal(str)
    cancelled = Signal()

    def __init__(self, host, scale=1.0):
        super().__init__(host)
        self.host = host
        self.scale = scale or 1
        self.setObjectName("keyboardOverlay")
        self.setStyleSheet(themed_stylesheet("""
            QWidget#keyboardOverlay { background: rgba(5, 8, 14, 95); }
            QFrame#keyboardPanel { background: #19212e; border: 1px solid #536585;
                border-radius: 16px; }
        """))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(round(36*self.scale), round(24*self.scale),
                                 round(36*self.scale), round(32*self.scale))
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.panel = QFrame()
        self.panel.setObjectName("keyboardPanel")
        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(round(20*self.scale), round(8*self.scale), round(20*self.scale), round(16*self.scale))
        self.keyboard = TextKeyboard(scale=self.scale)
        panel_layout.addWidget(self.keyboard)
        row.addWidget(self.panel, 8)
        row.addStretch(1)
        outer.addLayout(row)
        self.keyboard.accepted.connect(self.accepted.emit)
        self.keyboard.cancelled.connect(self.cancelled.emit)
        self.effect = QGraphicsOpacityEffect(self.panel)
        self.panel.setGraphicsEffect(self.effect)
        self.animation = QPropertyAnimation(self.effect, b"opacity", self)
        self.animation.setDuration(180)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        host.installEventFilter(self)
        self.setGeometry(host.rect())
        self.hide()

    def open(self, value="", title=""):
        self.setGeometry(self.host.rect())
        self.keyboard.begin(value, title or "Escribir")
        self.show()
        self.raise_()
        self.keyboard.text.setFocus()
        self.animation.stop()
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.start()

    def close_overlay(self):
        self.animation.stop()
        self.hide()

    def eventFilter(self, watched, event):
        if watched is self.host and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.host.rect())
        return super().eventFilter(watched, event)
