from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel
from PySide6.QtGui import QIcon
from pathlib import Path
from .brand_icons import BRANDS, brand_icon
from .accent import tile_icon, tint_icon


def card_icon(text, parent=None, *, name=None):
    label = QLabel(text, parent)
    if text in BRANDS:
        label.setText("")
        label.setPixmap(tile_icon("", text).pixmap(32, 32))
    elif name and name.casefold() == "bluetooth":
        label.setText("")
        label.setPixmap(tint_icon(QIcon(str(Path(__file__).resolve().parents[1] / "assets/bluetooth.svg"))).pixmap(32, 32))
    elif name and name.casefold() == "ver escritorio" and text == "▣":
        label.setText("")
        label.setPixmap(tile_icon(text, glyph_size=36).pixmap(32, 32))
    label.setObjectName("cardIcon")
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return label
