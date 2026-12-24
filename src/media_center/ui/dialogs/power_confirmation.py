"""Power, close, and logout confirmation overlay."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..accent import themed_stylesheet
from ..responsive import scale_stylesheet


class PowerConfirmationDialog(QDialog):
    confirmed = Signal(str)

    def __init__(self, action: str, parent):
        super().__init__(parent)
        self.action = action
        self.setObjectName("root")
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setStyleSheet(scale_stylesheet(themed_stylesheet("""
            QPushButton#powerChoice { color: #e8ecf5; background: rgba(57,68,84,163); border: 3px solid #3a4353; border-radius: 16px; padding: 18px 34px; font-size: 22px; font-weight: 650; min-width: 220px; }
            QPushButton#powerChoice[selected="true"] { color: #ffffff; background: #252f43; border: 4px solid #91adff; }
            QLabel#powerQuestion { font-size: 48px; font-weight: 700; color: #f7f8fc; }
            QLabel#powerDetail { font-size: 22px; color: #a3adbd; }
        """), parent._scale or 1))
        self.choices: list[QPushButton] = []
        self.selected = 0
        outer = QVBoxLayout(self)
        outer.setContentsMargins(80, 60, 80, 60)
        outer.addStretch(1)
        questions = {
            "reboot": "¿Quieres reiniciar el equipo?",
            "poweroff": "¿Quieres apagar el equipo?",
            "close": "¿Quieres cerrar Media Center?",
            "logout": "¿Quieres cerrar la sesión?",
        }
        title = QLabel(questions[action])
        title.setObjectName("powerQuestion")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail = QLabel("Se cerrará la sesión actual.")
        detail.setObjectName("powerDetail")
        detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(title)
        outer.addWidget(detail)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancelar")
        confirm = QPushButton({
            "reboot": "Reiniciar",
            "poweroff": "Apagar",
            "close": "Cerrar",
            "logout": "Cerrar sesión",
        }[action])
        for button in (cancel, confirm):
            button.setObjectName("powerChoice")
            self.choices.append(button)
            row.addWidget(button)
        row.addStretch(1)
        outer.addLayout(row)
        hint = QLabel("◀ ▶ / ELEGIR   ·   A / CONFIRMAR   ·   B / CANCELAR")
        hint.setObjectName("hint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addSpacing(28)
        outer.addWidget(hint)
        cancel.clicked.connect(self.reject)
        confirm.clicked.connect(self._confirm)
        self._focus_choice()

    def _focus_choice(self) -> None:
        for index, button in enumerate(self.choices):
            button.setProperty("selected", index == self.selected)
            button.style().unpolish(button)
            button.style().polish(button)

    def move_focus(self, dx: int, dy: int) -> None:
        direction = dx if dx else dy
        if direction:
            self.selected = 1 - self.selected
            self._focus_choice()

    def activate_focused(self) -> None:
        if self.selected == 0:
            self.reject()
        else:
            self._confirm()

    def _confirm(self) -> None:
        self.confirmed.emit(self.action)
        self.accept()

    def go_back(self) -> None:
        self.reject()

    def keyPressEvent(self, event) -> None:
        keymap = {
            Qt.Key.Key_Left: (-1, 0),
            Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1),
            Qt.Key.Key_Down: (0, 1),
        }
        if event.key() in keymap:
            self.move_focus(*keymap[event.key()])
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate_focused()
        elif event.key() == Qt.Key.Key_Escape:
            self.go_back()
        else:
            super().keyPressEvent(event)
