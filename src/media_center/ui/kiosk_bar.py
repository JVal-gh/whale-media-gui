"""Minimalist Wayland top bar with Whale styling for labwc + WPE/Cog sessions."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys

from media_center.ui.responsive import scale_stylesheet

BASE_HEIGHT = 1080
MIN_SCALE, MAX_SCALE = 0.75, 2.0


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
    #whale-return-btn {{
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
    }}
    #whale-return-btn label {{
        color: #eef3ff;
    }}
    #whale-return-btn:hover, #whale-return-btn:focus {{
        background-image: none;
        background-color: {safe_accent};
        color: #0b1018;
    }}
    #whale-return-btn:hover label, #whale-return-btn:focus label {{
        color: #0b1018;
    }}
    """
    return scale_stylesheet(css, scale).encode("utf-8")


def run_bar(title: str = "Web", accent: str = "#88a9ff", exit_command: str = "labwc --exit", scale: float | None = None) -> int:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gdk, Gtk, GtkLayerShell  # type: ignore[import-not-found]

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

    window.add(box)
    window.connect("destroy", quit_main)
    signal.signal(signal.SIGTERM, quit_main)
    signal.signal(signal.SIGINT, quit_main)

    window.show_all()
    Gtk.main()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", default="Web", help="Título del tile activo")
    parser.add_argument("--accent", default="#88a9ff", help="Color de acento de Whale (#RRGGBB)")
    parser.add_argument("--exit-cmd", default="labwc --exit", help="Comando para cerrar la sesión Wayland")
    parser.add_argument("--scale", type=float, default=None, help="Factor de escala (0,75 a 2,0); por defecto, según la altura de la pantalla")
    args = parser.parse_args(argv)
    try:
        return run_bar(title=args.title, accent=args.accent, exit_command=args.exit_cmd, scale=args.scale)
    except Exception as exc:
        print(f"whale-kiosk-bar error: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
