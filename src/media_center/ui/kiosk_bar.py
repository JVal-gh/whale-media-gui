"""Wayland top bar, independent floating menu, and OSK with Whale styling for labwc + WPE/Cog sessions."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import threading

from media_center.handoff import take_controller_permission
from media_center.input.wayland_controller import WaylandControllerBridge
from media_center.services.identity import xbox_battery
from media_center.ui.keyboard_backend import (
    LETTER_ROWS,
    SYMBOL_ROWS_PAGE_1,
    SYMBOL_ROWS_PAGE_2,
    KeyboardBackend,
    keyboard_controls,
    keyboard_rows,
)
from media_center.ui.responsive import scale_stylesheet

BASE_HEIGHT = 1080
MIN_SCALE, MAX_SCALE = 0.75, 2.0

SPECIAL_WTYPE_KEYS = {
    "Borrar": "BackSpace",
    "BackSpace": "BackSpace",
    "Intro": "Return",
    "Return": "Return",
    "Aceptar": "Return",
    "Tab": "Tab",
    "Up": "Up",
    "Down": "Down",
    "Left": "Left",
    "Right": "Right",
}


def build_wtype_command(key: str) -> list[str]:
    """Build the wtype argv for injecting a key or character into the focused Wayland client."""
    if not key:
        return []
    if key == "Shift+Tab":
        return ["wtype", "-M", "shift", "-k", "Tab", "-m", "shift"]
    special = SPECIAL_WTYPE_KEYS.get(key)
    if special is not None:
        return ["wtype", "-k", special]
    text = " " if key == "Espacio" else key
    return ["wtype", "--", text]


def inject_key(key: str) -> bool:
    """Inject a keystroke via wtype without crashing if wtype is missing or fails."""
    cmd = build_wtype_command(key)
    if not cmd:
        return False
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except (FileNotFoundError, OSError):
        return False


def clamp_scale(value: float) -> float:
    return max(MIN_SCALE, min(MAX_SCALE, float(value)))


def scale_for_height(height: int) -> float:
    """Scale from the 1080p design baseline using the output height in pixels."""
    return clamp_scale(height / BASE_HEIGHT) if height > 0 else 1.0


def _build_css(accent: str, scale: float = 1.0) -> bytes:
    safe_accent = accent if (isinstance(accent, str) and accent.startswith("#") and len(accent) in (4, 7)) else "#88a9ff"
    css = f"""
    window, #whale-kiosk-bar {{
        background-color: #0d131f;
        color: #e8eef7;
        border-bottom: 1px solid rgba(136, 169, 255, 0.24);
        font-family: "DejaVu Sans", system-ui, sans-serif;
    }}
    #whale-brand {{
        color: {safe_accent};
        font-weight: 700;
        font-size: 13px;
        letter-spacing: 0.6px;
    }}
    #whale-sep {{
        color: rgba(232, 238, 247, 0.35);
        font-size: 13px;
    }}
    #whale-title {{
        color: #e8eef7;
        font-weight: 600;
        font-size: 13px;
    }}
    #whale-return-btn, #whale-shortcut-hint {{
        background-image: none;
        background-color: rgba(136, 169, 255, 0.14);
        color: #eef3ff;
        border: 1px solid {safe_accent};
        border-radius: 999px;
        padding: 4px 14px;
        font-size: 12px;
        font-weight: 600;
        min-height: 24px;
        box-shadow: none;
        text-shadow: none;
        transition: none;
    }}
    #whale-shortcut-hint {{
        background-color: rgba(57, 68, 84, 0.55);
        border: 1px solid rgba(83, 101, 133, 0.85);
        color: #e4eaff;
    }}
    #whale-return-btn label, #whale-shortcut-hint label {{
        color: #eef3ff;
        transition: none;
    }}
    #whale-return-btn:hover, #whale-return-btn:focus,
    #whale-shortcut-hint:hover, #whale-shortcut-hint:focus {{
        background-image: none;
        background-color: #344968;
        border-color: {safe_accent};
        color: #ffffff;
    }}
    #whale-return-btn:hover label, #whale-return-btn:focus label,
    #whale-shortcut-hint:hover label, #whale-shortcut-hint:focus label {{
        color: #ffffff;
    }}
    #whale-kiosk-menu {{
        background-color: rgba(57, 68, 84, 0.90);
        color: #eef1f7;
        border: 1px solid #536585;
        border-radius: 16px;
    }}
    #whale-menu-title {{
        color: #eef1f7;
        font-size: 17px;
        font-weight: 600;
    }}
    #whale-menu-battery {{
        color: #c3cee2;
        font-size: 13px;
        font-weight: 600;
    }}
    #whale-menu-item {{
        background-image: none;
        background-color: rgba(57, 68, 84, 0.72);
        color: #eef1f7;
        border: 2px solid #39465b;
        border-radius: 10px;
        padding: 10px 14px;
        font-size: 16px;
        font-weight: 500;
        min-width: 288px;
        box-shadow: none;
        text-shadow: none;
        transition: none;
    }}
    #whale-menu-item label {{
        color: #eef1f7;
        transition: none;
    }}
    #whale-menu-item:hover, #whale-menu-item.selected {{
        background-image: none;
        background-color: #344968;
        border-color: {safe_accent};
        color: #ffffff;
    }}
    #whale-menu-item:hover label, #whale-menu-item.selected label {{
        color: #ffffff;
    }}
    #whale-kiosk-osk {{
        background-color: #19212e;
        color: #e8eef7;
        border: 1px solid #536585;
        border-radius: 16px;
    }}
    #whale-osk-key, #whale-osk-key-action {{
        background-image: none;
        background-color: #394454;
        color: #eef1f7;
        border: 2px solid #39465b;
        border-radius: 10px;
        padding: 10px 4px;
        font-size: 17px;
        font-weight: 500;
        min-width: 36px;
        min-height: 36px;
        box-shadow: none;
        text-shadow: none;
        transition: none;
    }}
    #whale-osk-key label, #whale-osk-key-action label {{
        color: #eef1f7;
        transition: none;
    }}
    #whale-osk-key:hover, #whale-osk-key.selected,
    #whale-osk-key-action:hover, #whale-osk-key-action.selected {{
        background-image: none;
        background-color: #344968;
        border: 2px solid {safe_accent};
        color: #ffffff;
    }}
    #whale-osk-key:hover label, #whale-osk-key.selected label,
    #whale-osk-key-action:hover label, #whale-osk-key-action.selected label {{
        color: #ffffff;
    }}
    #whale-osk-key-primary {{
        background-image: none;
        background-color: #3756e8;
        color: #ffffff;
        border: 2px solid #6984ff;
        border-radius: 10px;
        padding: 10px 8px;
        font-size: 17px;
        font-weight: 600;
        min-width: 64px;
        min-height: 36px;
        box-shadow: none;
        text-shadow: none;
        transition: none;
    }}
    #whale-osk-key-primary label {{
        color: #ffffff;
        transition: none;
    }}
    #whale-osk-key-primary:hover, #whale-osk-key-primary.selected {{
        background-image: none;
        background-color: #4567ff;
        border: 2px solid #b8c9ff;
        color: #ffffff;
    }}
    #whale-osk-hint {{
        color: #c3cee2;
        font-size: 15px;
        padding: 4px;
    }}
    """
    return scale_stylesheet(css, scale).encode("utf-8")


class WaylandKeyboard:
    """Independent GtkLayerShell floating keyboard backed by KeyboardBackend."""

    def __init__(self, Gtk, GtkLayerShell, *, scale: float = 1.0, monitor_width: int = 1920,
                 close_on_accept: bool = False, on_visibility_changed=None) -> None:
        self.Gtk = Gtk
        self.scale = clamp_scale(scale)
        self.close_on_accept = bool(close_on_accept)
        self.on_visibility_changed = on_visibility_changed
        self.backend = KeyboardBackend()
        self.visible = False
        self._spec_buttons = {}

        def px(value: int) -> int:
            return max(1, round(value * self.scale))

        self.window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        self.window.set_name("whale-kiosk-osk")
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        GtkLayerShell.init_for_window(self.window)
        GtkLayerShell.set_namespace(self.window, "whale-kiosk-osk")
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.BOTTOM, px(24))
        GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.NONE)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=px(8))
        outer.set_margin_start(px(20))
        outer.set_margin_end(px(20))
        outer.set_margin_top(px(12))
        outer.set_margin_bottom(px(14))
        target_width = max(px(640), round(monitor_width * 0.82))
        outer.set_size_request(target_width, -1)

        self.grid = Gtk.Grid()
        self.grid.set_row_spacing(max(4, px(6)))
        self.grid.set_column_spacing(max(4, px(6)))
        self.grid.set_column_homogeneous(True)
        outer.pack_start(self.grid, True, True, 0)

        hint = Gtk.Label(label="◀ ▶ ▲ ▼ / NAVEGAR    ·    A / ACEPTAR    ·    B / CANCELAR")
        hint.set_name("whale-osk-hint")
        hint.set_xalign(0.0)
        outer.pack_start(hint, False, False, 0)

        self.window.add(outer)
        self.rebuild()

    @property
    def is_visible(self) -> bool:
        return self.visible

    def show(self) -> None:
        self.visible = True
        self.backend.reset()
        self.rebuild()
        self.window.show_all()
        if self.on_visibility_changed is not None:
            self.on_visibility_changed(True)

    def hide(self) -> None:
        if not self.visible:
            return
        self.visible = False
        self.window.hide()
        if self.on_visibility_changed is not None:
            self.on_visibility_changed(False)

    def toggle(self) -> bool:
        if self.visible:
            self.hide()
        else:
            self.show()
        return self.visible

    def mark(self) -> None:
        focused = self.backend.focused_spec()
        for spec, btn in self._spec_buttons.items():
            ctx = btn.get_style_context()
            if spec == focused:
                ctx.add_class("selected")
            else:
                ctx.remove_class("selected")

    def move_focus(self, dx: int, dy: int) -> None:
        self.backend.move_focus(dx, dy)
        self.mark()

    def activate_focused(self) -> None:
        event = self.backend.activate_focused()
        self._handle_event(event)

    def press_key(self, key: str) -> None:
        event = self.backend.press_key(key)
        self._handle_event(event)

    def _handle_event(self, event) -> None:
        if event.kind == "cancel":
            self.hide()
            return
        if event.kind == "accept":
            inject_key("Return")
            if self.close_on_accept:
                self.hide()
            return
        if event.kind == "backspace":
            inject_key("Borrar")
        elif event.kind == "text":
            inject_key(event.text)
        if event.rebuild:
            self.rebuild()

    def rebuild(self) -> None:
        for child in list(self.grid.get_children()):
            self.grid.remove(child)
        self._spec_buttons = {}

        for spec in self.backend.specs:
            btn = self.Gtk.Button(label=spec.display)
            if spec.kind == "primary":
                btn.set_name("whale-osk-key-primary")
            elif spec.kind == "action":
                btn.set_name("whale-osk-key-action")
            else:
                btn.set_name("whale-osk-key")
            btn.set_can_focus(False)
            btn.connect("clicked", lambda _b, k=spec.key: self.press_key(k))
            self.grid.attach(btn, spec.col, spec.row, spec.col_span, spec.row_span)
            self._spec_buttons[spec] = btn

        self.mark()
        if self.visible:
            self.grid.show_all()


class WaylandShortcutMenu:
    """Independent GtkLayerShell floating shortcut menu matching Qt ShortcutMenu."""

    def __init__(self, Gtk, GtkLayerShell, *, scale: float = 1.0,
                 on_return=None, on_toggle_keyboard=None) -> None:
        self.scale = clamp_scale(scale)
        self.menu_scale = self.scale * (1 + 0.25 * max(0, self.scale - 1))
        self.on_return = on_return
        self.on_toggle_keyboard = on_toggle_keyboard
        self.visible = False
        self.selected_index = 0

        def px(value: int) -> int:
            return max(1, round(value * self.menu_scale))

        self.window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        self.window.set_name("whale-kiosk-menu")
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        GtkLayerShell.init_for_window(self.window)
        GtkLayerShell.set_namespace(self.window, "whale-kiosk-menu")
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.RIGHT, True)
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.BOTTOM, px(20))
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.RIGHT, px(20))
        GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.NONE)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=px(10))
        margin = px(16)
        box.set_margin_start(margin)
        box.set_margin_end(margin)
        box.set_margin_top(margin)
        box.set_margin_bottom(margin)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=px(12))
        self.title = Gtk.Label(label="Media Center")
        self.title.set_name("whale-menu-title")
        self.title.set_xalign(0.0)
        self.battery = Gtk.Label(label="")
        self.battery.set_name("whale-menu-battery")
        self.battery.set_xalign(1.0)
        header.pack_start(self.title, True, True, 0)
        header.pack_end(self.battery, False, False, 0)
        box.pack_start(header, False, False, 0)

        self.return_btn = Gtk.Button(label="Volver a Media Center")
        self.return_btn.set_name("whale-menu-item")
        self.return_btn.set_can_focus(False)
        self.return_btn.connect("clicked", lambda *_args: self._handle_return())

        self.keyboard_btn = Gtk.Button(label="Abrir teclado")
        self.keyboard_btn.set_name("whale-menu-item")
        self.keyboard_btn.set_can_focus(False)
        self.keyboard_btn.connect("clicked", lambda *_args: self._handle_keyboard())

        self.buttons = [self.return_btn, self.keyboard_btn]
        box.pack_start(self.return_btn, False, False, 0)
        box.pack_start(self.keyboard_btn, False, False, 0)
        self.window.add(box)
        self.mark()

    @property
    def is_visible(self) -> bool:
        return self.visible

    def set_keyboard_open(self, opened: bool) -> None:
        self.keyboard_btn.set_label("Cerrar teclado" if opened else "Abrir teclado")

    def set_battery_level(self, level: int | None) -> None:
        self.battery.set_label("" if level is None else f"{max(0, min(100, int(level)))}%")

    def mark(self) -> None:
        for i, btn in enumerate(self.buttons):
            ctx = btn.get_style_context()
            if i == self.selected_index:
                ctx.add_class("selected")
            else:
                ctx.remove_class("selected")

    def move_focus(self, dx: int, dy: int) -> None:
        delta = dy or dx
        if delta:
            self.selected_index = max(0, min(len(self.buttons) - 1, self.selected_index + (1 if delta > 0 else -1)))
            self.mark()

    def activate_focused(self) -> None:
        self.buttons[self.selected_index].clicked()

    def show(self) -> None:
        self.visible = True
        self.selected_index = 0
        self.mark()
        self.window.show_all()

    def hide(self) -> None:
        self.visible = False
        self.window.hide()

    def toggle(self) -> bool:
        if self.visible:
            self.hide()
        else:
            self.show()
        return self.visible

    def cancel(self) -> None:
        self.hide()

    def _handle_return(self) -> None:
        self.hide()
        if self.on_return is not None:
            self.on_return()

    def _handle_keyboard(self) -> None:
        self.hide()
        if self.on_toggle_keyboard is not None:
            self.on_toggle_keyboard()


class KioskBar:
    """Minimalist top bar displaying tile title, shortcut hint, and return action."""

    def __init__(self, Gtk, GtkLayerShell, *, title: str = "Web", scale: float = 1.0,
                 no_menu: bool = False, on_return=None, on_toggle_menu=None) -> None:
        self.scale = clamp_scale(scale)

        def px(value: int) -> int:
            return max(1, round(value * self.scale))

        self.window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        self.window.set_name("whale-kiosk-bar")
        self.window.set_decorated(False)
        self.window.set_resizable(False)

        GtkLayerShell.init_for_window(self.window)
        GtkLayerShell.set_namespace(self.window, "whale-kiosk-bar")
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.LEFT, True)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.RIGHT, True)
        GtkLayerShell.auto_exclusive_zone_enable(self.window)
        GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.NONE)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=px(10))
        box.set_margin_start(px(16))
        box.set_margin_end(px(14))
        box.set_margin_top(px(6))
        box.set_margin_bottom(px(6))

        brand = Gtk.Label(label="WHALE")
        brand.set_name("whale-brand")
        sep = Gtk.Label(label="·")
        sep.set_name("whale-sep")
        title_lbl = Gtk.Label(label=title)
        title_lbl.set_name("whale-title")

        return_btn = Gtk.Button(label="✕  Volver a Whale")
        return_btn.set_name("whale-return-btn")
        return_btn.set_can_focus(False)
        if on_return is not None:
            return_btn.connect("clicked", lambda *_args: on_return())

        box.pack_start(brand, False, False, 0)
        box.pack_start(sep, False, False, 0)
        box.pack_start(title_lbl, False, False, 0)
        box.pack_end(return_btn, False, False, 0)

        self.hint_btn = None
        if not no_menu:
            self.hint_btn = Gtk.Button(label="Ctrl + Alt + M  ·  Menú")
            self.hint_btn.set_name("whale-shortcut-hint")
            self.hint_btn.set_can_focus(False)
            if on_toggle_menu is not None:
                self.hint_btn.connect("clicked", lambda *_args: on_toggle_menu())
            box.pack_end(self.hint_btn, False, False, 0)

        self.window.add(box)

    def set_gamepad_available(self, available: bool) -> None:
        if self.hint_btn is not None:
            self.hint_btn.set_label(
                "View + Menu  /  Ctrl + Alt + M" if available else "Ctrl + Alt + M  ·  Menú"
            )

    def show(self) -> None:
        self.window.show_all()


def run_bar(
    title: str = "Web",
    accent: str = "#88a9ff",
    exit_command: str = "labwc --exit",
    scale: float | None = None,
    no_menu: bool = False,
    close_on_accept: bool = False,
) -> int:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell  # type: ignore[import-not-found]

    display = Gdk.Display.get_default()
    monitor = (display.get_primary_monitor() or display.get_monitor(0)) if display else None
    monitor_geom = monitor.get_geometry() if monitor else None
    if scale is None:
        scale = scale_for_height(monitor_geom.height) if monitor_geom else 1.0
    scale = clamp_scale(scale)
    monitor_width = monitor_geom.width if monitor_geom else 1920

    provider = Gtk.CssProvider()
    provider.load_from_data(_build_css(accent, scale))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )

    def quit_main(*_args) -> None:
        if Gtk.main_level() > 0:
            Gtk.main_quit()

    def on_return(*_args) -> None:
        try:
            subprocess.Popen(exit_command.split(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
        quit_main()

    menu = None
    keyboard = None

    def toggle_menu(*_args) -> bool:
        if menu is None:
            return True
        if keyboard is not None and keyboard.is_visible:
            keyboard.hide()
            return True
        menu.set_keyboard_open(keyboard.is_visible if keyboard is not None else False)
        menu.toggle()
        return True

    if not no_menu:
        menu = WaylandShortcutMenu(
            Gtk, GtkLayerShell,
            scale=scale,
            on_return=on_return,
            on_toggle_keyboard=lambda: keyboard.toggle() if keyboard is not None else None,
        )
        keyboard = WaylandKeyboard(
            Gtk, GtkLayerShell,
            scale=scale,
            monitor_width=monitor_width,
            close_on_accept=close_on_accept,
            on_visibility_changed=menu.set_keyboard_open,
        )

        sigusr1 = getattr(signal, "SIGUSR1", None)
        if sigusr1 is not None:
            if hasattr(GLib, "unix_signal_add"):
                GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sigusr1, toggle_menu)
            else:
                signal.signal(sigusr1, lambda *_args: GLib.idle_add(toggle_menu))

    bar = KioskBar(
        Gtk, GtkLayerShell,
        title=title,
        scale=scale,
        no_menu=no_menu,
        on_return=on_return,
        on_toggle_menu=toggle_menu,
    )
    bar.window.connect("destroy", quit_main)
    signal.signal(signal.SIGTERM, quit_main)
    signal.signal(signal.SIGINT, quit_main)

    controller_bridge = None
    battery_state = {"connected": False, "busy": False}

    def poll_battery_async() -> bool:
        if not battery_state["connected"] or battery_state["busy"] or menu is None:
            return True
        battery_state["busy"] = True

        def worker() -> None:
            try:
                level = xbox_battery()
            except Exception:
                level = None

            def apply_level() -> bool:
                battery_state["busy"] = False
                if battery_state["connected"] and menu is not None:
                    menu.set_battery_level(level)
                return False

            GLib.idle_add(apply_level)

        threading.Thread(target=worker, daemon=True).start()
        return True

    if not no_menu and menu is not None and keyboard is not None:
        def on_controller_move(dx: int, dy: int) -> None:
            if keyboard.is_visible:
                keyboard.move_focus(dx, dy)
            elif menu.is_visible:
                menu.move_focus(dx, dy)

        def on_controller_activate() -> None:
            if keyboard.is_visible:
                keyboard.activate_focused()
            elif menu.is_visible:
                menu.activate_focused()

        def on_controller_back() -> None:
            if keyboard.is_visible:
                keyboard.hide()
            elif menu.is_visible:
                menu.cancel()

        def on_controller_toggle_keyboard() -> None:
            if menu.is_visible:
                menu.hide()
            keyboard.toggle()

        def on_controller_key(key: str) -> None:
            if key == "Aceptar" and keyboard.is_visible:
                keyboard.press_key("Aceptar")
            else:
                inject_key(key)

        def on_controller_connection(connected: bool) -> None:
            battery_state["connected"] = connected
            bar.set_gamepad_available(connected)
            if connected:
                poll_battery_async()
            else:
                menu.set_battery_level(None)

        controller_bridge = WaylandControllerBridge(
            capture_allowed=take_controller_permission(os.environ),
            is_menu_open=lambda: menu.is_visible,
            is_keyboard_open=lambda: keyboard.is_visible,
            on_shortcut=toggle_menu,
            on_move=on_controller_move,
            on_activate=on_controller_activate,
            on_back=on_controller_back,
            on_toggle_keyboard=on_controller_toggle_keyboard,
            on_key=on_controller_key,
            on_connection_changed=on_controller_connection,
        )
        GLib.timeout_add(16, controller_bridge.poll)
        GLib.timeout_add_seconds(60, poll_battery_async)

    bar.show()
    try:
        Gtk.main()
    finally:
        if controller_bridge is not None:
            controller_bridge.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", default="Web", help="Título del tile activo")
    parser.add_argument("--accent", default="#88a9ff", help="Color de acento de Whale (#RRGGBB)")
    parser.add_argument("--exit-cmd", default="labwc --exit", help="Comando para cerrar la sesión Wayland")
    parser.add_argument("--scale", type=float, default=None, help="Factor de escala (0,75 a 2,0); por defecto, según la altura de la pantalla")
    parser.add_argument("--no-menu", action="store_true", default=False, help="Desactiva el menú flotante, el teclado en pantalla y SIGUSR1")
    parser.add_argument("--close-on-accept", action="store_true", default=False, help="Cierra el teclado en pantalla automáticamente al pulsar Aceptar")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run_bar(
            title=args.title,
            accent=args.accent,
            exit_command=args.exit_cmd,
            scale=args.scale,
            no_menu=args.no_menu,
            close_on_accept=args.close_on_accept,
        )
    except Exception as exc:
        print(f"whale-kiosk-bar error: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
