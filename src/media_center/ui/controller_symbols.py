from html import escape
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def button_icon(name, size=18):
    uri = (ASSETS / ("xbox-" + name + ".svg")).resolve().as_uri()
    return f'<img src="{escape(uri, quote=True)}" width="{size}" height="{size}" />'


def controller_chord(size=18):
    return button_icon("view", size) + " + " + button_icon("menu", size)


def keyboard_shortcuts():
    return button_icon("view") + " / BORRAR    ·    " + button_icon("menu") + " / ACEPTAR"
