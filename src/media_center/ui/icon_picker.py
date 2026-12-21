import string
import unicodedata
import re
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QFont, QFontDatabase, QRawFont, QIcon, QPixmap, QPainter, QColor, QAction
from PySide6.QtWidgets import (QApplication, QWidget, QGridLayout, QVBoxLayout, QHBoxLayout,
                               QScrollArea, QPushButton, QLabel, QLineEdit, QListWidget)
from .card_icon import card_icon
from .brand_icons import BRANDS, brand_icon
from .accent import accent_tint, themed_stylesheet
from .responsive import scale_stylesheet

ASSETS = Path(__file__).resolve().parents[1] / "assets"
GROUPS = {
    "Smileys & Emotion": "Caras y emociones", "People & Body": "Personas",
    "Component": "Componentes", "Animals & Nature": "Animales y naturaleza",
    "Food & Drink": "Comida y bebida", "Travel & Places": "Viajes y lugares",
    "Activities": "Actividades", "Objects": "Objetos", "Symbols": "Símbolos emoji",
    "Flags": "Banderas",
}


@lru_cache(maxsize=1)
def icon_catalog():
    symbols = list(string.punctuation) + list("◉▶⌁▣◈✥⚙★☆♥♦♣♠✓✕↻⏻☀☾♫♪")
    ranges = [(0x2190, 0x2300), (0x2300, 0x2800), (0x2800, 0x2C00),
              (0x1D000, 0x1D250)]
    for start, end in ranges:
        symbols.extend(chr(n) for n in range(start, end)
                       if unicodedata.category(chr(n))[0] in "SP")
    groups = {"Símbolos": list(dict.fromkeys(symbols))}
    group = None
    try:
        for line in (ASSETS / "emoji-test.txt").read_text(encoding="utf-8").splitlines():
            if line.startswith("# group: "):
                group = GROUPS.get(line[9:].strip(), line[9:].strip())
                groups.setdefault(group, [])
            elif group and "; fully-qualified" in line:
                codes = line.split(";", 1)[0].strip().split()
                groups[group].append("".join(chr(int(c, 16)) for c in codes))
    except OSError:
        pass
    return {name: list(dict.fromkeys(items)) for name, items in groups.items() if items}


@lru_cache(maxsize=1)
def load_emoji_font():
    font_id = QFontDatabase.addApplicationFont(str(ASSETS / "NotoColorEmoji-Regular.ttf"))
    families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    if families:
        app = QApplication.instance()
        font = app.font()
        font.setFamilies(list(dict.fromkeys(font.families() + families)))
        app.setFont(font)
    return families[0] if families else ""


def displayable_catalog(emoji_family):
    fonts = [QApplication.font(), QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)]
    if emoji_family:
        fonts.append(QFont(emoji_family))
    raw = [QRawFont.fromFont(font) for font in fonts]
    def supported(icon):
        base = icon.removesuffix("\ufe0f")
        # A single character, optionally with its emoji presentation selector.
        return (len(base) == 1 and unicodedata.category(base)[0] not in "CM"
                and any(font.isValid() and font.supportsCharacter(ord(base)) for font in raw))
    return {group: [icon for icon in icons if supported(icon)]
            for group, icons in icon_catalog().items()
            if any(supported(icon) for icon in icons)}


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if unicodedata.category(c) != "Mn")


@lru_cache(maxsize=1)
def search_terms():
    terms = {}
    for group, items in icon_catalog().items():
        for item in items:
            terms[item] = normalize(group + " " + " ".join(unicodedata.name(c, "") for c in item))
    try:
        for line in (ASSETS / "emoji-test.txt").read_text(encoding="utf-8").splitlines():
            if "; fully-qualified" not in line:
                continue
            match = re.search(r" E[\d.]+ (.+)$", line)
            if match:
                icon = "".join(chr(int(c, 16)) for c in line.split(";", 1)[0].split())
                terms[icon] = normalize(terms.get(icon, "") + " " + match.group(1))
    except OSError:
        pass
    annotations = {}
    for filename in ("annotations-es.xml", "annotations-derived-es.xml"):
        try:
            for entry in ET.parse(ASSETS / filename).iter("annotation"):
                icon = entry.get("cp", "").replace("\ufe0f", "")
                annotations[icon] = annotations.get(icon, "") + " " + (entry.text or "")
        except (OSError, ET.ParseError):
            pass
    for icon in terms:
        terms[icon] = normalize(terms[icon] + annotations.get(icon.replace("\ufe0f", ""), ""))
    aliases = {"🎮": "mando juego videojuegos game controller", "🎬": "cine película peliculas",
               "📺": "televisión tele tv", "🐱": "gato", "🐶": "perro", "❤️": "corazón amor",
               "⚙️": "ajustes configuración engranaje", "🔊": "sonido volumen altavoz",
               "📁": "carpeta archivo", "💻": "ordenador computadora pc", "🎵": "música"}
    for icon, words in aliases.items():
        terms[icon] = normalize(terms.get(icon, "") + " " + words)
    terms.update({key: normalize(name + ' logotipos marcas') for key, name in BRANDS.items()})
    return terms


def keyboard_icon():
    pix = QPixmap(28, 22)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setPen(accent_tint("#c5d5ff"))
    painter.drawRoundedRect(1, 2, 25, 17, 3, 3)
    for y in (6, 10):
        for x in (5, 9, 13, 17, 21):
            painter.drawPoint(x, y)
    painter.drawLine(7, 15, 20, 15)
    painter.end()
    return QIcon(pix)





from bisect import bisect_right
from PySide6.QtCore import QSize, QRect, QRectF, QEvent
from PySide6.QtWidgets import QScrollArea


class IconCanvas(QWidget):
    clicked = Signal(int)

    def __init__(self, picker):
        super().__init__()
        self.picker = picker
        self.cells = []
        self.icons = []
        self.sections = []
        self.starts = []
        self.setMouseTracking(True)

    def reflow(self, width, groups):
        self.cells, self.icons, self.sections, self.starts = [], [], [], []
        cell = self.picker.cell_size
        columns = max(1, (width - 16) // cell.width())
        y = 8
        for group, (name, icons) in enumerate(groups):
            if not icons:
                continue
            self.starts.append(y)
            self.sections.append(group)
            y += 38
            for n, icon in enumerate(icons):
                self.cells.append(QRect(8 + (n % columns) * cell.width(),
                                        y + (n // columns) * cell.height(),
                                        cell.width(), cell.height()))
                self.icons.append(icon)
            y += ((len(icons) + columns - 1) // columns) * cell.height() + 14
        self.resize(max(1, width), max(1, y + 8))
        self.update()

    def index_at(self, pos):
        for i, rect in enumerate(self.cells):
            if rect.contains(pos):
                return i
        return -1

    def mousePressEvent(self, event):
        i = self.index_at(event.position().toPoint())
        if i >= 0:
            self.clicked.emit(i)
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = event.rect()
        heading = QFont(self.font())
        heading.setPixelSize(18)
        heading.setWeight(QFont.Weight.DemiBold)
        painter.setFont(heading)
        painter.setPen(QColor("#aebcd4"))
        for y, group in zip(self.starts, self.sections):
            if y + 38 >= clip.top() and y <= clip.bottom():
                painter.drawText(QRect(12, y, self.width()-24, 34),
                                 Qt.AlignmentFlag.AlignVCenter, self.picker.groups[group])
        icon_font = QFont(self.picker.icon_font)
        painter.setFont(icon_font)
        for i, rect in enumerate(self.cells):
            if rect.top() > clip.bottom():
                break
            if rect.bottom() < clip.top():
                continue
            active = self.picker.in_grid and i == self.picker.index
            box = QRectF(rect).adjusted(3, 3, -3, -3)
            painter.setPen(accent_tint("#91adff") if active else QColor("#39465b"))
            fill = accent_tint("#91adff")
            fill.setAlpha(35)
            painter.setBrush(fill if active else Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box, 8, 8)
            painter.setPen(accent_tint("#b8c9ff"))
            if self.icons[i] in BRANDS:
                brand_icon(self.icons[i]).paint(painter, box.toRect().adjusted(12, 8, -12, -8), Qt.AlignmentFlag.AlignCenter)
            else:
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self.icons[i])


class IconPicker(QWidget):
    selected = Signal(str)

    def __init__(self, parent=None, scale=1.0):
        super().__init__(parent)
        self.emoji_font = load_emoji_font()
        self.catalog = displayable_catalog(self.emoji_font)
        self.catalog["Logotipos de marcas"] = list(BRANDS)
        self.groups = list(self.catalog)
        self.group = 0
        self.index = -2
        self.in_grid = False
        self.query = ""
        self.cell_size = QSize(76, 64)
        self.icon_font = QFont(QApplication.font())
        self.icon_font.setPixelSize(31)
        self.icon_font.setWeight(QFont.Weight.Bold)
        self.setObjectName("iconPicker")
        self.setStyleSheet(scale_stylesheet(themed_stylesheet("""
            QWidget#iconPicker, QScrollArea#iconScroll, QListWidget#iconCategories {
                background: transparent; border: 1px solid #39465b; border-radius: 8px; }
            QListWidget#iconCategories[chosen="true"], QScrollArea#iconScroll[chosen="true"] {
                border: 2px solid #91adff; }
            QListWidget#iconCategories::item { padding: 10px; color: #cdd7e8; }
            QListWidget#iconCategories::item:selected { background: #344968; color: white; }
        """), scale))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setObjectName("iconSearch")
        self.search.setPlaceholderText("Buscar símbolos o emojis…")
        self.search.setStyleSheet(scale_stylesheet(
            "QLineEdit#iconSearch { background: transparent; color: #eef1f7;"
            " border: 1px solid #536585; border-radius: 8px; padding: 10px; font-size: 19px; }", scale))
        self.keyboard_action = QAction(keyboard_icon(), "Abrir teclado en pantalla", self.search)
        self.search.addAction(self.keyboard_action, QLineEdit.ActionPosition.TrailingPosition)
        self.keyboard_action.triggered.connect(self.open_search_keyboard)
        self.search.returnPressed.connect(self.open_search_keyboard)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(150)
        self.search_timer.timeout.connect(self.apply_search)
        self.search.textChanged.connect(lambda _: self.search_timer.start())
        layout.addWidget(self.search)
        content = QHBoxLayout()
        self.categories = QListWidget()
        self.categories.setObjectName("iconCategories")
        self.categories.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.categories.addItems(self.groups)
        self.categories.setCurrentRow(0)
        self.categories.currentRowChanged.connect(self.category_selected)
        self.categories.itemClicked.connect(lambda item: self.category_selected(self.categories.row(item)))
        content.addWidget(self.categories, 2)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("iconScroll")
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setWidgetResizable(False)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        self.canvas = IconCanvas(self)
        self.scroll.setWidget(self.canvas)
        self.canvas.setObjectName("emojiCanvas")
        self.canvas.setAutoFillBackground(False)
        self.canvas.setStyleSheet("QWidget#emojiCanvas { background: transparent; }")
        self.scroll.viewport().setObjectName("emojiViewport")
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.viewport().setStyleSheet("QWidget#emojiViewport { background: transparent; }")
        self.canvas.clicked.connect(self.pick_index)
        self.scroll.viewport().installEventFilter(self)
        self.scroll.verticalScrollBar().valueChanged.connect(self.sync_category)
        content.addWidget(self.scroll, 8)
        layout.addLayout(content, 1)
        self.reflow()

    def eventFilter(self, obj, event):
        if obj is self.scroll.viewport() and event.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self.reflow)
        return super().eventFilter(obj, event)

    def open_search_keyboard(self):
        self.window().open_text_keyboard(self.search.text(), "Buscar símbolos o emojis", self.search.setText)

    def reflow(self):
        width = self.scroll.viewport().width()
        if width < 1:
            return
        terms = search_terms() if self.query else {}
        groups = [(group, [icon for icon in self.catalog[group]
                           if not self.query or all(word in terms.get(icon, "") or word == icon
                                                    for word in self.query.split())])
                  for group in self.groups]
        old_icon = self.canvas.icons[self.index] if self.in_grid and 0 <= self.index < len(self.canvas.icons) else None
        self.canvas.reflow(width, groups)
        if old_icon in self.canvas.icons:
            self.index = self.canvas.icons.index(old_icon)
        self.sync_category()

    def apply_search(self):
        self.query = normalize(self.search.text().strip())
        self.index, self.in_grid = -1, False
        self.reflow()
        self.scroll.verticalScrollBar().setValue(0)
        self.mark()

    def category_selected(self, row):
        if row < 0:
            return
        self.search_timer.stop()
        if self.query:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self.query = ""
            self.reflow()
        self.group = row
        self.index, self.in_grid = -2, False
        if row in self.canvas.sections:
            y = self.canvas.starts[self.canvas.sections.index(row)]
            self.scroll.verticalScrollBar().setValue(y)
        self.mark()

    def sync_category(self, *_):
        if not self.canvas.starts:
            return
        bar = self.scroll.verticalScrollBar()
        section = max(0, bisect_right(self.canvas.starts, bar.value() + 12) - 1)
        if bar.maximum() > 0 and bar.value() == bar.maximum():
            section = len(self.canvas.sections) - 1
        self.group = self.canvas.sections[section]
        self.categories.blockSignals(True)
        self.categories.setCurrentRow(self.group)
        self.categories.scrollToItem(self.categories.currentItem())
        self.categories.blockSignals(False)

    def mark(self):
        for widget, chosen in ((self.categories, self.index == -2), (self.scroll, self.in_grid)):
            if widget.property("chosen") != chosen:
                widget.setProperty("chosen", chosen)
                widget.style().unpolish(widget)
                widget.style().polish(widget)
        if self.index == -1:
            self.search.setFocus(Qt.FocusReason.OtherFocusReason)
        self.canvas.update()

    def reveal(self):
        if 0 <= self.index < len(self.canvas.cells):
            rect = self.canvas.cells[self.index]
            bar = self.scroll.verticalScrollBar()
            if rect.top() < bar.value():
                bar.setValue(rect.top())
            elif rect.bottom() >= bar.value() + self.scroll.viewport().height():
                bar.setValue(rect.bottom() - self.scroll.viewport().height() + 1)

    def move_focus(self, dx, dy):
        if self.index == -1:
            if dy > 0:
                self.index = -2
        elif self.index == -2:
            if dy:
                row = max(0, min(len(self.groups)-1, self.group + dy))
                if row != self.group:
                    self.categories.setCurrentRow(row)
                self.index = -2
            elif dx > 0 and self.canvas.cells:
                self.in_grid = True
                y = self.scroll.verticalScrollBar().value()
                self.index = next((i for i, r in enumerate(self.canvas.cells) if r.bottom() >= y), 0)
            elif dx < 0:
                self.index = -1
        elif self.in_grid and self.canvas.cells:
            rect = self.canvas.cells[self.index]
            if dx:
                target = self.index + dx
                if dx < 0 and (target < 0 or self.canvas.cells[target].top() != rect.top()):
                    self.in_grid, self.index = False, -2
                elif 0 <= target < len(self.canvas.cells) and self.canvas.cells[target].top() == rect.top():
                    self.index = target
            elif dy:
                candidates = [(i, r) for i, r in enumerate(self.canvas.cells)
                              if (r.top() - rect.top()) * dy > 0]
                if not candidates and dy < 0:
                    self.in_grid, self.index = False, -1
                elif candidates:
                    nearest = min(candidates, key=lambda pair: (abs(pair[1].top()-rect.top()),
                                                                abs(pair[1].left()-rect.left())))
                    self.index = nearest[0]
        if self.in_grid:
            self.reveal()
        self.mark()

    def pick_index(self, index):
        self.in_grid, self.index = True, index
        self.mark()
        self.selected.emit(self.canvas.icons[index])

    def activate_focused(self):
        if self.index == -1:
            self.open_search_keyboard()
        elif self.in_grid and 0 <= self.index < len(self.canvas.icons):
            self.selected.emit(self.canvas.icons[self.index])
