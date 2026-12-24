"""Decoupled system UI layer: header/power menu, notices, curtains, and keyboard."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QPoint,
    QPropertyAnimation,
    QSettings,
    QTimer,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ..i18n import EN
from .responsive import responsive_metrics
from .text_keyboard import KeyboardOverlay
from .transitions import FadeCurtain
from .widgets import HeaderToolButton, header_container, home_breadcrumb


_HEADER_CAPTIONS = (
    "Opciones",
    "Cerrar Media Center",
    "Cerrar sesión",
    "Suspender pantalla",
    "Reiniciar",
    "Apagar",
)


class SystemHeader(QObject):
    """Shared system header bar with clock, caption, and collapsible power dropdown."""

    optionsRequested = Signal()
    closeRequested = Signal()
    logoutRequested = Signal()
    screenSleepRequested = Signal()
    rebootRequested = Signal()
    poweroffRequested = Signal()

    def __init__(self, breadcrumb_text: str, dropdown_parent: QWidget, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._expanded = False
        self._expand_animation: QVariantAnimation | None = None
        self._expand_effects: list[QGraphicsOpacityEffect] = []
        self._caption_animation: QVariantAnimation | None = None
        self._caption_effect: QGraphicsOpacityEffect | None = None
        self._caption_text = ""

        layout = QHBoxLayout()
        self.layout = layout
        self.breadcrumb = home_breadcrumb(breadcrumb_text)
        self.clock = QLabel()
        self.clock.setObjectName("clock")
        self.clock.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.clock.setFixedHeight(54)

        self.caption = QLabel()
        self.caption.setObjectName("subtitle")
        self.caption.setAlignment(Qt.AlignmentFlag.AlignRight)

        self.settings = self._make_button("⚙", "settingsButton", "Opciones", self.optionsRequested.emit)
        self.settings.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.close_ui = self._make_button("×", "logoutButton", "Cerrar Media Center", self.closeRequested.emit)
        self.logout = self._make_button("⇥", "logoutButton", "Cerrar sesión y volver a LightDM", self.logoutRequested.emit)
        self.sleep_screen = self._make_button("☽", "logoutButton", "Suspender pantalla", self.screenSleepRequested.emit)
        self.reboot = self._make_button("↻", "logoutButton", "Reiniciar el equipo", self.rebootRequested.emit)
        self.poweroff = self._make_button("⏻", "logoutButton", "Apagar el equipo", self.poweroffRequested.emit)

        layout.addWidget(self.breadcrumb)
        layout.addStretch(1)

        date_group = QVBoxLayout()
        date_group.setContentsMargins(0, 0, 0, 0)
        date_group.setSpacing(2)
        date_group.setAlignment(Qt.AlignmentFlag.AlignTop)
        date_group.addWidget(self.clock)
        date_group.addWidget(self.caption)
        layout.addLayout(date_group)
        layout.addSpacing(32)

        controls = QVBoxLayout()
        controls.setSpacing(6)
        controls.setAlignment(Qt.AlignmentFlag.AlignTop)
        controls.addWidget(self.settings)
        layout.addLayout(controls)

        self.header_widget = header_container(layout, 114)

        self.dropdown = QWidget(dropdown_parent)
        dropdown_layout = QVBoxLayout(self.dropdown)
        dropdown_layout.setContentsMargins(0, 0, 0, 0)
        dropdown_layout.setSpacing(6)
        for button in self.buttons()[1:]:
            dropdown_layout.addWidget(button)
        self.dropdown.hide()

        self.update_clock()

    def _make_button(self, text: str, object_name: str, tooltip: str, callback) -> HeaderToolButton:
        button = HeaderToolButton()
        button.setFixedSize(60, 54)
        button.setObjectName(object_name)
        button.setText(text)
        button.setToolTip(tooltip)
        button.clicked.connect(callback)
        return button

    def buttons(self) -> tuple[HeaderToolButton, ...]:
        return (self.settings, self.close_ui, self.logout, self.sleep_screen, self.reboot, self.poweroff)

    def button_count(self) -> int:
        return len(self.buttons())

    def position_dropdown(self) -> None:
        parent = self.dropdown.parentWidget()
        if parent is None:
            return
        spacing = self.dropdown.layout().spacing() if self.dropdown.layout() is not None else 6
        origin = self.settings.mapTo(parent, QPoint(0, self.settings.height() + spacing))
        self.dropdown.adjustSize()
        self.dropdown.setGeometry(origin.x(), origin.y(), self.settings.width(), self.dropdown.sizeHint().height())
        self.dropdown.raise_()

    def contains_cursor(self) -> bool:
        pos = QCursor.pos()
        return any(button.isVisible() and button.rect().contains(button.mapFromGlobal(pos)) for button in self.buttons())

    def hovered_index(self) -> int | None:
        pos = QCursor.pos()
        return next(
            (i for i, button in enumerate(self.buttons()) if button.isVisible() and button.rect().contains(button.mapFromGlobal(pos))),
            None,
        )

    def set_expanded(self, expanded: bool) -> None:
        buttons = self.buttons()
        expanded = bool(expanded)
        if self._expand_animation is None:
            effects: list[QGraphicsOpacityEffect] = []
            for button in buttons[1:]:
                effect = QGraphicsOpacityEffect(button)
                effect.setOpacity(1.0 if expanded else 0.0)
                button.setGraphicsEffect(effect)
                button.setVisible(expanded)
                effects.append(effect)
            self._expand_effects = effects
            self._expanded = expanded
            self.dropdown.setVisible(expanded)
            if expanded:
                self.position_dropdown()

            animation = QVariantAnimation(self)
            animation.setDuration(300)
            animation.setEasingCurve(QEasingCurve.Type.Linear)

            def update_faces(value, e=effects):
                step = 45 if len(e) > 2 else 90
                span = max(1, 300 - step * max(0, len(e) - 1))
                for index, effect in enumerate(e):
                    progress = max(0.0, min(1.0, (float(value) * 300 - index * step) / span))
                    effect.setOpacity(progress * progress * (3 - 2 * progress))

            def finish():
                if not self._expanded:
                    for button in buttons[1:]:
                        button.hide()
                    self.dropdown.hide()

            animation.valueChanged.connect(update_faces)
            animation.finished.connect(finish)
            self._expand_animation = animation
            return

        if self._expanded == expanded:
            return
        self._expanded = expanded
        animation = self._expand_animation
        animation.stop()
        start = animation.currentValue()
        start = float(start) if start is not None else (0.0 if expanded else 1.0)
        if expanded:
            for button in buttons[1:]:
                button.show()
            self.dropdown.show()
            self.position_dropdown()
        animation.setStartValue(start)
        animation.setEndValue(1.0 if expanded else 0.0)
        animation.setDuration(max(1, round(300 * abs((1.0 if expanded else 0.0) - start))))
        animation.start()

    def set_caption(self, index: int | None) -> None:
        text = _HEADER_CAPTIONS[index] if index is not None and 0 <= index < len(_HEADER_CAPTIONS) else ""
        if self._caption_animation is None:
            effect = QGraphicsOpacityEffect(self.caption)
            effect.setOpacity(0.0)
            self.caption.setGraphicsEffect(effect)
            animation = QVariantAnimation(self)
            animation.setDuration(170)
            animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
            animation.valueChanged.connect(lambda value, e=effect: e.setOpacity(float(value)))
            self._caption_effect = effect
            self._caption_animation = animation
        if self._caption_text == text:
            return
        self._caption_text = text
        animation = self._caption_animation
        animation.stop()
        start = self._caption_effect.opacity()
        if text:
            self.caption.setText(text)
            start = 0.0
        animation.setStartValue(start)
        animation.setEndValue(1.0 if text else 0.0)
        animation.start()

    def set_focused_index(self, selected: int | None) -> None:
        for i, button in enumerate(self.buttons()):
            focused = i == selected
            if button.property("focused") != focused:
                button.setProperty("focused", focused)
                button.style().unpolish(button)
                button.style().polish(button)
        if selected is not None and 0 <= selected < len(self.buttons()):
            self.buttons()[selected].setFocus(Qt.FocusReason.OtherFocusReason)

    def set_scale(self, scale: float, layout_config: dict | None = None) -> None:
        metrics = responsive_metrics(scale, layout_config)
        self.header_widget.setFixedHeight(metrics["header_height"])
        self.clock.setFixedHeight(metrics["clock_height"])
        for button in self.buttons():
            button.setFixedSize(metrics["header_button_width"], metrics["header_button_height"])
        if self.dropdown.layout() is not None:
            self.dropdown.layout().setSpacing(metrics["dropdown_spacing"])
        self.position_dropdown()

    def update_clock(self) -> None:
        now = datetime.now()
        weekdays = ("LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM")
        months = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")
        value = f"{now:%H:%M}   ·   {weekdays[now.weekday()]} {now.day:02d} {months[now.month - 1]}"
        if self.clock.text() != value:
            self.clock.setText(value)

    def reset_animations(self) -> None:
        if self._expand_animation is not None:
            self._expand_animation.stop()
            self._expand_animation.deleteLater()
            self._expand_animation = None
        if self._caption_animation is not None:
            self._caption_animation.stop()
            self._caption_animation.deleteLater()
            self._caption_animation = None
        self._expand_effects.clear()
        self._caption_effect = None
        self._caption_text = ""


class RuntimeNoticeBanner(QObject):
    """Floating bottom notice banner decoupled from individual home views."""

    def __init__(self, parent_widget: QWidget, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._parent_widget = parent_widget
        self._label: QLabel | None = None
        self._timer: QTimer | None = None

    @property
    def label(self) -> QLabel | None:
        return self._label

    def _ensure_widgets(self) -> tuple[QLabel, QTimer]:
        if self._label is None:
            label = QLabel(self._parent_widget)
            label.setObjectName("runtimeNotice")
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            label.hide()
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(label.hide)
            self._label = label
            self._timer = timer
        return self._label, self._timer

    def show_message(self, message: str, duration: int = 5000, scale: float = 1.0) -> None:
        label, timer = self._ensure_widgets()
        if QSettings("MediaCenter", "MediaCenterUI").value("language", "es") == "en":
            message = EN.get(message, message)
        label.setText(message)
        self.reposition(scale)
        label.show()
        label.raise_()
        timer.start(duration)

    def reposition(self, scale: float = 1.0) -> None:
        if self._label is None:
            return
        scale = scale or 1.0
        area = self._parent_widget.rect()
        self._label.ensurePolished()
        margin = round(24 * scale)
        text_width = self._label.fontMetrics().horizontalAdvance(self._label.text())
        width = max(1, min(area.width() - 2 * margin, round(900 * scale), text_width + round(42 * scale)))
        height = max(round(48 * scale), self._label.heightForWidth(width))
        self._label.setGeometry(
            (area.width() - width) // 2,
            max(0, area.height() - height - round(88 * scale)),
            width,
            height,
        )

    def hide(self) -> None:
        if self._timer is not None:
            self._timer.stop()
        if self._label is not None:
            self._label.hide()

    def is_visible(self) -> bool:
        return self._label is not None and self._label.isVisible()


class SystemCurtainController(QObject):
    """Owns Silent Handoff close curtain, launch fade surface, and screen-sleep overlay."""

    visibilityChanged = Signal()

    def __init__(self, host_widget: QWidget) -> None:
        super().__init__(host_widget)
        self._host = host_widget
        self.handoff_curtain: FadeCurtain | None = None
        self.fade_callback = None

        self.fade_surface = QWidget(host_widget)
        self.fade_surface.setStyleSheet("background-color: #0b0e14;")
        self.fade_effect = QGraphicsOpacityEffect(self.fade_surface)
        self.fade_surface.setGraphicsEffect(self.fade_effect)
        self.fade_animation = QPropertyAnimation(self.fade_effect, b"opacity", self)
        self.fade_animation.setDuration(450)
        self.fade_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.fade_animation.finished.connect(self._finish_fade)
        self.fade_surface.hide()

        self.sleep_overlay = QWidget(host_widget)
        self.sleep_overlay.setStyleSheet("background-color: #000000;")
        self.sleep_overlay.hide()

    def _finish_fade(self) -> None:
        callback, self.fade_callback = self.fade_callback, None
        if callback is not None:
            callback()

    def is_fading(self) -> bool:
        return self.fade_callback is not None

    def is_fade_visible(self) -> bool:
        return self.fade_surface.isVisible()

    def is_sleep_overlay_visible(self) -> bool:
        return self.sleep_overlay.isVisible()

    def sync_geometry(self, central_geometry, window_rect) -> None:
        self.fade_surface.setGeometry(central_geometry)
        self.sleep_overlay.setGeometry(window_rect)

    def fade_to_black(self, on_finished) -> None:
        self.fade_surface.setGeometry(self._host.centralWidget().geometry() if hasattr(self._host, "centralWidget") and self._host.centralWidget() is not None else self._host.rect())
        self.fade_effect.setOpacity(0.0)
        self.fade_surface.show()
        self.fade_surface.raise_()
        self.visibilityChanged.emit()
        self.fade_callback = on_finished
        self.fade_animation.stop()
        self.fade_animation.setStartValue(0.0)
        self.fade_animation.setEndValue(1.0)
        self.fade_animation.start()

    def fade_from_black(self, on_finished) -> None:
        def finish():
            self.fade_surface.hide()
            self.visibilityChanged.emit()
            if on_finished is not None:
                on_finished()

        self.fade_callback = finish
        self.fade_animation.stop()
        self.fade_animation.setStartValue(1.0)
        self.fade_animation.setEndValue(0.0)
        self.fade_animation.start()

    def show_sleep_overlay(self) -> None:
        self.sleep_overlay.setGeometry(self._host.rect())
        self.sleep_overlay.show()
        self.sleep_overlay.raise_()
        self.visibilityChanged.emit()

    def hide_sleep_overlay(self) -> None:
        self.sleep_overlay.hide()
        self.visibilityChanged.emit()

    def start_handoff_close(self, on_finished, *, quick_view=None) -> bool:
        if self.handoff_curtain is not None:
            return False
        handle = self._host.windowHandle()
        if not self._host.isVisible() or handle is None or not handle.isExposed():
            on_finished()
            return True
        if quick_view is not None:
            quick_view.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop, False)
        self.handoff_curtain = FadeCurtain(self._host, closing=True)
        self.handoff_curtain.finished.connect(on_finished)
        self.handoff_curtain.start()
        return True


class SystemKeyboardController(QObject):
    """Coordinates the on-screen KeyboardOverlay (backed by KeyboardBackend) for MainWindow."""

    def __init__(self, host_widget: QWidget, controller) -> None:
        super().__init__(host_widget)
        self._host = host_widget
        self._controller = controller
        self.overlay: KeyboardOverlay | None = None
        self._callbacks = None
        self._previous_focus = None
        self._auto_skip = None

    def is_visible(self) -> bool:
        return self.overlay is not None and self.overlay.isVisible()

    def open(self, value: str = "", title: str = "", accepted=None, cancelled=None, *, scale: float = 1.0) -> None:
        if self.overlay is None:
            self.overlay = KeyboardOverlay(self._host, scale or 1.0)
            self.overlay.accepted.connect(lambda text: self.finish(True, text))
            self.overlay.cancelled.connect(lambda: self.finish(False))
        self._previous_focus = QApplication.focusWidget()
        self._callbacks = (accepted, cancelled)
        self._controller.keyboard_active = True
        self.overlay.open(value, title)

    def finish(self, accepted: bool, text: str = "") -> None:
        self._controller.keyboard_active = False
        callbacks, self._callbacks = self._callbacks, None
        if self.overlay is not None:
            self.overlay.close_overlay()
        focus, self._previous_focus = self._previous_focus, None
        if focus is not None:
            self._auto_skip = focus
            focus.setFocus(Qt.FocusReason.OtherFocusReason)
        if callbacks:
            callback = callbacks[0 if accepted else 1]
            if callback:
                callback(text) if accepted else callback()

    def move_focus(self, dx: int, dy: int) -> None:
        if self.overlay is not None:
            self.overlay.keyboard.move_focus(dx, dy)

    def activate_focused(self) -> None:
        if self.overlay is not None:
            self.overlay.keyboard.activate_focused()

    def handle_controller_action(self, accept: bool, *, shortcut_menu=None) -> None:
        if shortcut_menu is not None and shortcut_menu.is_open() and shortcut_menu.in_keyboard:
            keyboard = shortcut_menu.keyboard
        elif self.is_visible():
            keyboard = self.overlay.keyboard
        else:
            return
        keyboard.press_key("Aceptar" if accept else "Borrar")

    def handle_controller_focus(self, _old, focused, *, last_input: str, keyboard_active: bool, scale: float = 1.0) -> None:
        if focused is not self._auto_skip:
            self._auto_skip = None
        if not isinstance(focused, QLineEdit) or not self._host.isAncestorOf(focused):
            return
        if last_input != "controller" or keyboard_active:
            return
        if self.overlay is not None and self.overlay.isAncestorOf(focused):
            return
        QTimer.singleShot(0, lambda target=focused: self._open_if_still_focused(target, scale))

    def _open_if_still_focused(self, target: QLineEdit, scale: float) -> None:
        if (
            QApplication.focusWidget() is target
            and target is not self._auto_skip
            and not self._controller.keyboard_active
        ):
            self.open(
                target.text(),
                target.placeholderText() or target.accessibleName() or "Escribir",
                target.setText,
                scale=scale,
            )
