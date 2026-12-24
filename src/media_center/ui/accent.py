from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
import re

COLORS = {"Azul": "#91adff", "Cian": "#35d5e5", "Verde": "#63d69a",
          "Violeta": "#b49aff", "Ámbar": "#f0bd62", "Rosa": "#f28fc5"}


def accent_color():
    return QSettings("MediaCenter", "MediaCenterUI").value("accent", COLORS["Azul"])


ACCENT_TONES = {
    "#91adff", "#b8c9ff", "#c5d5ff", "#252f43", "#344968", "#303e59",
    "#4567ff", "#3756e8", "#6984ff", "#354662", "#202b3d", "#536585", "#394d70",
}


def accent_tint(value, accent=None):
    """Recolor an accent shade while retaining its relative brightness."""
    original = QColor(value)
    chosen = QColor(accent or accent_color())
    if not chosen.isValid() or chosen.name() == COLORS["Azul"]:
        return original
    if original.name() == COLORS["Azul"]:
        result = QColor(chosen)
    else:
        default = QColor(COLORS["Azul"])
        saturation = min(1.0, chosen.hsvSaturationF() * original.hsvSaturationF()
                         / max(0.01, default.hsvSaturationF()))
        value = min(1.0, original.valueF() * chosen.valueF() / max(0.01, default.valueF()))
        result = QColor.fromHsvF(max(0.0, chosen.hsvHueF()), saturation, value)
    result.setAlpha(original.alpha())
    return result


def themed_stylesheet(style):
    accent = accent_color()
    pattern = r"#[0-9a-fA-F]{6}\b|rgba\(\s*52\s*,\s*73\s*,\s*104\s*,\s*(\d+)\s*\)"
    def replace(match):
        token = match.group(0)
        if match.group(1) is not None:
            color = accent_tint("#344968", accent)
            return f"rgba({color.red()},{color.green()},{color.blue()},{match.group(1)})"
        return accent_tint(token, accent).name() if token.lower() in ACCENT_TONES else token
    return re.sub(pattern, replace, style)


def tile_icon(symbol, brand=None, glyph_size=None, *, size: int = 40):
    from .brand_icons import brand_icon
    size = max(16, int(size))
    pad = max(1, round(3 * size / 40))
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if brand:
        brand_icon(brand).paint(painter, pad, pad, size - 2 * pad, size - 2 * pad)
    else:
        font = painter.font()
        base_glyph = glyph_size or 27
        font.setPixelSize(max(10, round(base_glyph * size / 40)))
        painter.setFont(font)
        painter.setPen(QColor(accent_color()))
        painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, symbol)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pix.rect(), QColor(accent_color()))
    painter.end()
    return QIcon(pix)


def tint_icon(source, *, size: int = 32):
    size = max(16, int(size))
    pix = source.pixmap(size, size)
    painter = QPainter(pix)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pix.rect(), QColor(accent_color()))
    painter.end()
    return QIcon(pix)
