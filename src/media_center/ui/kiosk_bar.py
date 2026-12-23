"""Minimalist Wayland top bar, floating menu, and OSK with Whale styling for labwc + WPE/Cog sessions."""

from __future__ import annotations

import argparse
import signal
import subprocess
import sys

from media_center.ui.responsive import scale_stylesheet

BASE_HEIGHT = 1080
MIN_SCALE, MAX_SCALE = 0.75, 2.0

LETTER_ROWS = ("1234567890-", "qwertyuiop/", "asdfghjklñ:", "zxcvbnm,.?!")
SYMBOL_ROWS_PAGE_1 = ("@#$%&^~€£¥¢", "\\|_áéíóúñü", "ÁÉÍÓÚÑÜ+-*/", "()[]{}<>=")
SYMBOL_ROWS_PAGE_2 = ("1234567890-", "!¡?¿.,:;…/", "«»'`\"()[]{}", "<>+-=*/_%")

SPECIAL_WTYPE_KEYS = {
    "Borrar": "BackSpace",
    "BackSpace": "BackSpace",
    "Intro": "Return",
    "Return": "Return",
}


def keyboard_rows(upper: bool = False, symbols: bool = False, symbol_page: int = 1) -> list[str]:
    """Return the 4 character rows matching media_center.ui.text_keyboard.TextKeyboard."""
    if symbols:
        return list(SYMBOL_ROWS_PAGE_1 if symbol_page == 1 else SYMBOL_ROWS_PAGE_2)
    rows = list(LETTER_ROWS)
    return [row.upper() for row in rows] if upper else rows


def keyboard_controls(symbols: bool = False, symbol_page: int = 1) -> list[tuple[str, int]]:
    """Return the bottom control row as (label, column_span) tuples."""
    if symbols:
        page_label = "Más" if symbol_page == 1 else "Anterior"
        return [("Letras", 4), (page_label, 4), ("Espacio", 14)]
    return [("Mayús", 4), ("Símbolos", 4), ("Espacio", 14)]


def build_wtype_command(key: str) -> list[str]:
    """Build the wtype argv for injecting a key or character into the focused Wayland client."""
    if not key:
        return []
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
    #whale-return-btn, #whale-menu-btn {{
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
    #whale-return-btn label, #whale-menu-btn label {{
        color: #eef3ff;
        transition: none;
    }}
    #whale-return-btn:hover, #whale-return-btn:focus,
    #whale-menu-btn:hover, #whale-menu-btn:focus {{
        background-image: none;
        background-color: #344968;
        border-color: {safe_accent};
        color: #ffffff;
    }}
    #whale-return-btn:hover label, #whale-return-btn:focus label,
    #whale-menu-btn:hover label, #whale-menu-btn:focus label {{
        color: #ffffff;
    }}
    #whale-kiosk-menu {{
        background-color: #131b29;
        color: #e8eef7;
        border: 1px solid {safe_accent};
        border-radius: 14px;
    }}
    #whale-menu-item {{
        background-image: none;
        background-color: #1f2b3d;
        color: #eef3ff;
        border: 1px solid rgba(136, 169, 255, 0.28);
        border-radius: 10px;
        padding: 10px 18px;
        font-size: 14px;
        font-weight: 600;
        min-width: 180px;
        box-shadow: none;
        text-shadow: none;
        transition: none;
    }}
    #whale-menu-item label {{
        color: #eef3ff;
        transition: none;
    }}
    #whale-menu-item:hover, #whale-menu-item:focus {{
        background-image: none;
        background-color: #344968;
        border-color: {safe_accent};
        color: #ffffff;
    }}
    #whale-menu-item:hover label, #whale-menu-item:focus label {{
        color: #ffffff;
    }}
    #whale-kiosk-osk {{
        background-color: #131b29;
        color: #e8eef7;
        border: 1px solid {safe_accent};
        border-radius: 16px;
    }}
    #whale-osk-key {{
        background-image: none;
        background-color: #293548;
        color: #eef1f7;
        border: 1px solid #39465b;
        border-radius: 8px;
        padding: 8px 6px;
        font-size: 15px;
        font-weight: 600;
        min-width: 36px;
        min-height: 36px;
        box-shadow: none;
        text-shadow: none;
        transition: none;
    }}
    #whale-osk-key:hover, #whale-osk-key:focus {{
        background-image: none;
        background-color: #344968;
        border-color: {safe_accent};
        color: #ffffff;
    }}
    #whale-osk-key-primary {{
        background-image: none;
        background-color: {safe_accent};
        color: #0b1018;
        border: 1px solid {safe_accent};
        border-radius: 8px;
        padding: 8px 10px;
        font-size: 14px;
        font-weight: 700;
        min-width: 64px;
        min-height: 36px;
        box-shadow: none;
        text-shadow: none;
        transition: none;
    }}
    #whale-osk-key-primary label {{
        color: #0b1018;
    }}
    #whale-osk-key-action {{
        background-image: none;
        background-color: #1f2b3d;
        color: #eef1f7;
        border: 1px solid rgba(136, 169, 255, 0.35);
        border-radius: 8px;
        padding: 8px 10px;
        font-size: 14px;
        font-weight: 600;
        min-width: 64px;
        min-height: 36px;
        box-shadow: none;
        text-shadow: none;
        transition: none;
    }}
    #whale-osk-key-action:hover, #whale-osk-key-action:focus {{
        background-image: none;
        background-color: #344968;
        border-color: {safe_accent};
    }}
    """
    return scale_stylesheet(css, scale).encode("utf-8")


def run_bar(
    title: str = "Web",
    accent: str = "#88a9ff",
    exit_command: str = "labwc --exit",
    scale: float | None = None,
    no_menu: bool = False,
) -> int:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell  # type: ignore[import-not-found]

    window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    window.set_name("whale-kiosk-bar")
    window.set_decorated(False)
    window.set_resizable(False)

    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_namespace(window, "whale-kiosk-bar")
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.TOP)
    GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.TOP, True)
    GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.LEFT, True)
    GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.RIGHT, True)
    GtkLayerShell.auto_exclusive_zone_enable(window)
    GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.NONE)

    if scale is None:
        display = Gdk.Display.get_default()
        monitor = (display.get_primary_monitor() or display.get_monitor(0)) if display else None
        scale = scale_for_height(monitor.get_geometry().height) if monitor else 1.0
    scale = clamp_scale(scale)

    def px(value: int) -> int:
        return max(1, round(value * scale))

    provider = Gtk.CssProvider()
    provider.load_from_data(_build_css(accent, scale))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )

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

    def quit_main(*_args) -> None:
        if Gtk.main_level() > 0:
            Gtk.main_quit()

    def on_return(*_args) -> None:
        try:
            subprocess.Popen(exit_command.split(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
        quit_main()

    return_btn.connect("clicked", on_return)

    box.pack_start(brand, False, False, 0)
    box.pack_start(sep, False, False, 0)
    box.pack_start(title_lbl, False, False, 0)
    box.pack_end(return_btn, False, False, 0)

    if not no_menu:
        osk_state = {"upper": False, "symbols": False, "symbol_page": 1, "visible": False}
        menu_visible = {"open": False}

        # --- Floating menu (Layer.OVERLAY, KeyboardMode.NONE) ---
        menu_win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        menu_win.set_name("whale-kiosk-menu")
        menu_win.set_decorated(False)
        menu_win.set_resizable(False)
        GtkLayerShell.init_for_window(menu_win)
        GtkLayerShell.set_namespace(menu_win, "whale-kiosk-menu")
        GtkLayerShell.set_layer(menu_win, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_anchor(menu_win, GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_anchor(menu_win, GtkLayerShell.Edge.RIGHT, True)
        GtkLayerShell.set_margin(menu_win, GtkLayerShell.Edge.TOP, px(44))
        GtkLayerShell.set_margin(menu_win, GtkLayerShell.Edge.RIGHT, px(14))
        GtkLayerShell.set_keyboard_mode(menu_win, GtkLayerShell.KeyboardMode.NONE)

        menu_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=px(8))
        menu_box.set_margin_start(px(12))
        menu_box.set_margin_end(px(12))
        menu_box.set_margin_top(px(12))
        menu_box.set_margin_bottom(px(12))

        menu_return_btn = Gtk.Button(label="Volver a Whale")
        menu_return_btn.set_name("whale-menu-item")
        menu_return_btn.set_can_focus(False)
        menu_return_btn.connect("clicked", on_return)

        menu_osk_btn = Gtk.Button(label="Abrir teclado")
        menu_osk_btn.set_name("whale-menu-item")
        menu_osk_btn.set_can_focus(False)

        menu_close_btn = Gtk.Button(label="Cerrar menú")
        menu_close_btn.set_name("whale-menu-item")
        menu_close_btn.set_can_focus(False)

        menu_box.pack_start(menu_return_btn, False, False, 0)
        menu_box.pack_start(menu_osk_btn, False, False, 0)
        menu_box.pack_start(menu_close_btn, False, False, 0)
        menu_win.add(menu_box)

        # --- On-screen keyboard (Layer.OVERLAY, KeyboardMode.NONE, anchored BOTTOM) ---
        osk_win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        osk_win.set_name("whale-kiosk-osk")
        osk_win.set_decorated(False)
        osk_win.set_resizable(False)
        GtkLayerShell.init_for_window(osk_win)
        GtkLayerShell.set_namespace(osk_win, "whale-kiosk-osk")
        GtkLayerShell.set_layer(osk_win, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_anchor(osk_win, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_margin(osk_win, GtkLayerShell.Edge.BOTTOM, px(14))
        GtkLayerShell.set_keyboard_mode(osk_win, GtkLayerShell.KeyboardMode.NONE)

        osk_grid = Gtk.Grid()
        osk_grid.set_row_spacing(px(6))
        osk_grid.set_column_spacing(px(6))
        osk_grid.set_margin_start(px(14))
        osk_grid.set_margin_end(px(14))
        osk_grid.set_margin_top(px(12))
        osk_grid.set_margin_bottom(px(12))
        osk_win.add(osk_grid)

        def set_menu_visible(show: bool) -> None:
            menu_visible["open"] = show
            if show:
                menu_osk_btn.set_label("Cerrar teclado" if osk_state["visible"] else "Abrir teclado")
                menu_win.show_all()
            else:
                menu_win.hide()

        def set_osk_visible(show: bool) -> None:
            osk_state["visible"] = show
            menu_osk_btn.set_label("Cerrar teclado" if show else "Abrir teclado")
            if show:
                rebuild_osk()
                osk_win.show_all()
            else:
                osk_win.hide()

        def toggle_menu(*_args) -> bool:
            set_menu_visible(not menu_visible["open"])
            return True

        def toggle_osk(*_args) -> None:
            opening = not osk_state["visible"]
            set_osk_visible(opening)
            if opening:
                set_menu_visible(False)

        def on_osk_key(key: str) -> None:
            if key == "Cerrar":
                set_osk_visible(False)
                return
            if key == "Mayús":
                osk_state["upper"] = not osk_state["upper"]
                osk_state["symbols"] = False
                osk_state["symbol_page"] = 1
                rebuild_osk()
                return
            if key in ("Símbolos", "Letras"):
                osk_state["symbols"] = not osk_state["symbols"]
                osk_state["symbol_page"] = 1
                rebuild_osk()
                return
            if key in ("Más", "Anterior"):
                osk_state["symbol_page"] = 2 if key == "Más" else 1
                rebuild_osk()
                return
            inject_key(key)
            if osk_state["upper"] and not osk_state["symbols"] and key not in ("Borrar", "Intro", "Espacio"):
                osk_state["upper"] = False
                rebuild_osk()

        def rebuild_osk() -> None:
            for child in list(osk_grid.get_children()):
                osk_grid.remove(child)

            rows = keyboard_rows(
                upper=osk_state["upper"],
                symbols=osk_state["symbols"],
                symbol_page=osk_state["symbol_page"],
            )
            for r, line in enumerate(rows):
                for c, ch in enumerate(line):
                    btn = Gtk.Button(label=ch)
                    btn.set_name("whale-osk-key")
                    btn.set_can_focus(False)
                    btn.connect("clicked", lambda _b, k=ch: on_osk_key(k))
                    osk_grid.attach(btn, c * 2, r, 2, 1)

            back_btn = Gtk.Button(label="⌫")
            back_btn.set_name("whale-osk-key-action")
            back_btn.set_can_focus(False)
            back_btn.connect("clicked", lambda _b: on_osk_key("Borrar"))
            osk_grid.attach(back_btn, 22, 0, 3, 1)

            close_btn = Gtk.Button(label="Cerrar")
            close_btn.set_name("whale-osk-key-action")
            close_btn.set_can_focus(False)
            close_btn.connect("clicked", lambda _b: on_osk_key("Cerrar"))
            osk_grid.attach(close_btn, 22, 1, 3, 2)

            intro_btn = Gtk.Button(label="Intro")
            intro_btn.set_name("whale-osk-key-primary")
            intro_btn.set_can_focus(False)
            intro_btn.connect("clicked", lambda _b: on_osk_key("Intro"))
            osk_grid.attach(intro_btn, 22, 3, 3, 2)

            col = 0
            for label, span in keyboard_controls(
                symbols=osk_state["symbols"],
                symbol_page=osk_state["symbol_page"],
            ):
                btn = Gtk.Button(label=label)
                btn.set_name("whale-osk-key-action" if label != "Espacio" else "whale-osk-key")
                btn.set_can_focus(False)
                btn.connect("clicked", lambda _b, k=label: on_osk_key(k))
                osk_grid.attach(btn, col, 4, span, 1)
                col += span

            if osk_state["visible"]:
                osk_grid.show_all()

        menu_osk_btn.connect("clicked", toggle_osk)
        menu_close_btn.connect("clicked", lambda *_args: set_menu_visible(False))

        menu_btn = Gtk.Button(label="☰  Menú")
        menu_btn.set_name("whale-menu-btn")
        menu_btn.set_can_focus(False)
        menu_btn.connect("clicked", toggle_menu)
        box.pack_end(menu_btn, False, False, 0)

        sigusr1 = getattr(signal, "SIGUSR1", None)
        if sigusr1 is not None:
            if hasattr(GLib, "unix_signal_add"):
                GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sigusr1, toggle_menu)
            else:
                signal.signal(sigusr1, lambda *_args: GLib.idle_add(toggle_menu))

    window.add(box)
    window.connect("destroy", quit_main)
    signal.signal(signal.SIGTERM, quit_main)
    signal.signal(signal.SIGINT, quit_main)

    window.show_all()
    Gtk.main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", default="Web", help="Título del tile activo")
    parser.add_argument("--accent", default="#88a9ff", help="Color de acento de Whale (#RRGGBB)")
    parser.add_argument("--exit-cmd", default="labwc --exit", help="Comando para cerrar la sesión Wayland")
    parser.add_argument("--scale", type=float, default=None, help="Factor de escala (0,75 a 2,0); por defecto, según la altura de la pantalla")
    parser.add_argument("--no-menu", action="store_true", default=False, help="Desactiva el menú flotante, el teclado en pantalla y SIGUSR1")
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
        )
    except Exception as exc:
        print(f"whale-kiosk-bar error: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
