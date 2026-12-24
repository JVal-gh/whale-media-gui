"""Full-window confirmation and progress panel for controller reconnection."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..accent import themed_stylesheet


class ResyncPanel(QWidget):
    """Full-window confirmation and progress for controller reconnection."""

    def __init__(self, parent):
        super().__init__(parent)
        self.host = parent
        self.stage = "confirm"
        self.selected = 0
        self.setObjectName("root")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.base_stylesheet = themed_stylesheet("""
            QLabel#resyncTitle { color: #f7f8fc; font-size: 44px; font-weight: 700; }
            QLabel#resyncDetail { color: #b7c1d0; font-size: 22px; }
            QLabel#resyncCheck { color: #49d783; font-size: 64px; font-weight: 700; }
            QPushButton#resyncChoice { color: white; background: #394454; border: 2px solid #536176; border-radius: 14px; padding: 16px 30px; font-size: 22px; }
            QPushButton#resyncChoice[selected="true"] { border: 3px solid #91adff; background: #303e54; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(80, 60, 80, 60)
        layout.addStretch(1)
        self.check = QLabel()
        self.check.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.check.setObjectName("resyncCheck")
        layout.addWidget(self.check)
        self.check_animation = QPropertyAnimation(self.check, b"maximumHeight", self)
        self.check_animation.setDuration(450)
        self.check_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.title = QLabel()
        self.title.setObjectName("resyncTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title)
        self.detail = QLabel()
        self.detail.setObjectName("resyncDetail")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)
        layout.addSpacing(30)
        row = QHBoxLayout()
        row.addStretch(1)
        self.buttons = []
        for _ in range(2):
            button = QPushButton()
            button.setObjectName("resyncChoice")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(button)
            self.buttons.append(button)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        self.buttons[0].clicked.connect(lambda: self.choose(0))
        self.buttons[1].clicked.connect(lambda: self.choose(1))
        self.hide()

    def confirm_page(self):
        self.stage = "confirm"
        self.selected = 0
        self.check.hide()
        self.title.setText("¿Resincronizar el mando Xbox?")
        self.detail.setText(
            "Pon el otro mando Xbox en modo de sincronización. Si falla el cambio, "
            "se intentará recuperar el mando anterior."
        )
        self.buttons[0].setText("Cancelar")
        self.buttons[1].setText("Continuar")
        for button in self.buttons:
            button.show()
        self.refresh_choices()

    def progress(self, message):
        self.stage = "running"
        self.check.hide()
        self.title.setText("Resincronizando mando Xbox")
        self.detail.setText(message)
        for button in self.buttons:
            button.hide()

    def complete(self, success, message):
        self.stage = "done"
        self.selected = 0
        self.title.setText("Resincronización completada" if success else "No se pudo resincronizar")
        self.detail.setText(message)
        self.check.setText("✓" if success else "")
        self.check.setVisible(success)
        if success:
            self.check_animation.stop()
            self.check_animation.setStartValue(0)
            self.check_animation.setEndValue(round(90 * (self.host._scale or 1)))
            self.check_animation.start()
        self.buttons[0].setText("Finalizado" if success else "Volver")
        self.buttons[0].show()
        self.buttons[1].hide()
        self.refresh_choices()

    def refresh_choices(self):
        for i, button in enumerate(self.buttons):
            button.setProperty("selected", i == self.selected)
            button.style().unpolish(button)
            button.style().polish(button)

    def move_focus(self, dx, dy):
        if self.stage == "confirm" and (dx or dy):
            self.selected = 1 if (dx or dy) > 0 else 0
            self.refresh_choices()

    def choose(self, index):
        if self.stage == "confirm":
            if index == 1:
                self.progress("Comprobando el dispositivo Bluetooth…")
                self.host.start_controller_resync()
            else:
                self.hide()
        elif self.stage == "done":
            self.hide()
            self.host.open_options()

    def activate_focused(self):
        self.choose(self.selected)

    def go_back(self):
        if self.stage != "running":
            self.choose(0)
