"""Provide Whale's shortcuts inside its temporary XFCE session."""

import os
import sys

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from .handoff import take_controller_permission
from .i18n import InterfaceLanguage
from .input.controller import Controller
from .input.desktop import DesktopInput
from .input.desktop_hotkey import DesktopHotkey
from .services.identity import xbox_battery
from .services.query import BackgroundQuery
from .ui.return_hint import DesktopReturnHint
from .ui.shortcut_menu import ExternalTextSender, ShortcutMenu


def main(logout_command: str, mode: str) -> int:
    os.environ["QT_QPA_PLATFORM"] = "xcb"
    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    family = ("DejaVu Sans" if "DejaVu Sans" in QFontDatabase.families()
              else QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family())
    app.setFont(QFont(family))
    language = InterfaceLanguage(app)
    screen = app.primaryScreen()
    geometry = screen.geometry()
    scale = max(.75, min(2, geometry.width() / 1920, geometry.height() / 1080))
    menu = ShortcutMenu(round(scale, 2), require_choice=True)
    menu.setWindowTitle("Media Center")
    hint = DesktopReturnHint(screen, round(scale, 2), language.language)
    hotkey = DesktopHotkey(app)
    controller = Controller(app, capture_allowed=take_controller_permission(os.environ))
    controller_connected = False
    controller_battery: int | None = None
    battery_query = BackgroundQuery(app)
    battery_timer = QTimer(app)
    battery_timer.setInterval(60000)
    logout = QProcess(app)

    def set_battery(level):
        nonlocal controller_battery
        if controller_connected:
            controller_battery = level
            menu.battery.set_level(controller_battery)

    def poll_battery():
        if controller_connected:
            battery_query.request(xbox_battery)

    battery_query.ready.connect(set_battery)
    battery_timer.timeout.connect(poll_battery)

    def show_menu():
        if logout.state() != QProcess.ProcessState.NotRunning:
            return
        if menu.is_open():
            return
        if controller.desktop is not None:
            controller.desktop.release_buttons()
        controller.shortcut_open = True
        controller.direction = (0, 0)
        hint.hide()
        menu.title.setText("Media Center")
        menu.battery.set_level(controller_battery if controller_connected else None)
        if controller_connected:
            battery_query.request(xbox_battery)
        menu.show_menu(screen)

    def close_menu():
        hotkey.set_escape_active(False)
        controller.shortcut_open = False
        controller.keyboard_active = False
        controller.direction = (0, 0)
        hint.reveal()

    def open_keyboard():
        controller.keyboard_active = True
        hotkey.set_escape_active(True)

    def show_logout_error():
        if not menu.is_open():
            show_menu()
        menu.title.setText("No se pudo cerrar XFCE.")
        if language.language == "en":
            language.translate_widgets()
        menu.position()

    hotkey.activated.connect(show_menu)
    hotkey.keyboard_mouse.connect(lambda: hint.set_input(False))
    hotkey.escape_requested.connect(menu.close_panel)
    menu.closed.connect(close_menu)
    menu.keyboard_opened.connect(open_keyboard)
    menu.keyboard_closed.connect(lambda: hotkey.set_escape_active(False))
    menu.return_requested.connect(lambda: logout.start(logout_command, ["--logout", "--fast"]))
    logout.started.connect(hint.hide)
    logout.errorOccurred.connect(lambda _: show_logout_error())
    logout.finished.connect(lambda code, status: show_logout_error()
                            if code or status != QProcess.ExitStatus.NormalExit else None)

    if mode == "native":
        controller.move.connect(menu.move_focus)
        controller.activate.connect(menu.activate_focused)
        controller.back.connect(menu.close_panel)

        def controller_connected_cb(_name):
            nonlocal controller_connected, controller_battery
            controller_connected = True
            controller_battery = None
            hint.gamepad_available = True
            hint.set_input(True)
            if not hint.isVisible() and not menu.isVisible():
                hint.reveal()
            battery_query.request(xbox_battery, replace=True)

        def controller_unavailable_cb(_message):
            nonlocal controller_connected, controller_battery
            controller_connected = False
            controller_battery = None
            hint.gamepad_available = False
            menu.battery.set_level(None)

        def controller_activity():
            hint.set_input(True)
            if hotkey.display:
                hotkey.previous_keys, hotkey.previous_buttons = hotkey.snapshot()

        def controller_shortcut():
            controller_activity()
            show_menu()

        controller.connected.connect(controller_connected_cb)
        controller.unavailable.connect(controller_unavailable_cb)
        controller.desktop_activity.connect(controller_activity)
        controller.shortcut_requested.connect(controller_shortcut)
        controller.keyboard_delete.connect(lambda: menu.keyboard.press_key("Borrar"))
        controller.keyboard_accept.connect(lambda: menu.keyboard.press_key("Aceptar"))
        hint.gamepad_available = controller.enter_desktop() and controller.evdev is not None
        battery_timer.start()

    # Keep keyboard use independent of controller availability.
    desktop = controller.desktop
    if desktop is None:
        try:
            desktop = DesktopInput(None)
        except (OSError, RuntimeError) as error:
            print(f"Could not start the XFCE on-screen keyboard: {error}", file=sys.stderr)
            menu.buttons[1].setEnabled(False)
    sender = ExternalTextSender(lambda: desktop, app)
    sender.keyboard_panel = menu
    menu.typed.connect(sender.send)
    hint.keyboard_available = hotkey.start()
    if not hint.keyboard_available:
        print("Could not register Ctrl+Alt+M in the XFCE session", file=sys.stderr)
    hint.reveal(expanded=True)
    QTimer.singleShot(1500, lambda: hint.raise_() if hint.isVisible() else None)
    try:
        return app.exec()
    finally:
        battery_timer.stop()
        hotkey.stop()
        if desktop is not None and desktop is not controller.desktop:
            desktop.close()
        controller.close()


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
