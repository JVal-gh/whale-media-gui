import configparser
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QGridLayout, QStackedWidget

from .section_header import SectionHeader
from .transitions import enable_page_fades


def settings_catalog():
    groups = {"Personal": [], "Hardware": [], "Sistema": [], "Otros": []}
    for path in sorted(Path("/usr/share/applications").glob("*.desktop")):
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            parser.read(path, encoding="utf-8")
            entry = parser["Desktop Entry"]
            cats = entry.get("Categories", "").split(";")
            if "X-XFCE-SettingsDialog" not in cats or entry.get("Hidden", "").lower() == "true":
                continue
            group = ("Personal" if "X-XFCE-PersonalSettings" in cats else
                     "Hardware" if "X-XFCE-HardwareSettings" in cats else
                     "Sistema" if "X-XFCE-SystemSettings" in cats else "Otros")
            groups[group].append((entry.get("Name[es]", entry.get("Name", path.stem)), path.stem))
        except (OSError, configparser.Error, KeyError):
            continue
    return {k: sorted(v, key=lambda x: x[0].casefold()) for k, v in groups.items() if v}


class SystemSettings(QWidget):
    def __init__(self, host):
        super().__init__(host)
        from .main_window import MediaCard

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.host = host
        self.setObjectName("root")
        self.setStyleSheet(host.styleSheet())
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.catalog = settings_catalog()
        self.groups = list(self.catalog)
        self.index = 0
        self.scale = host._scale or 1
        px = lambda n: max(1, round(n * self.scale))
        layout = QVBoxLayout(self)
        margins = host.layout_config.get("margins", {})
        layout.setContentsMargins(*(px(margins.get(k, v)) for k, v in
                                    zip(("left", "top", "right", "bottom"), (64, 44, 64, 34))))
        layout.setSpacing(px(host.layout_config.get("outer_spacing", 26)))
        self.header = SectionHeader("MEDIA  /  AJUSTES DEL SISTEMA", px(host.layout_config.get("header_height", 114)))
        layout.addWidget(self.header)
        self.title = QLabel("Ajustes del sistema")
        self.title.setObjectName("title")
        self.subtitle = QLabel("Selecciona una categoría de XFCE")
        self.subtitle.setObjectName("subtitle")
        heading = QVBoxLayout()
        heading.setSpacing(px(5))
        heading.addWidget(self.title)
        heading.addWidget(self.subtitle)
        layout.addLayout(heading)
        self.pages = QStackedWidget()
        enable_page_fades(self.pages)
        layout.addWidget(self.pages, 1)
        self.categories_page = QWidget()
        category_layout = QVBoxLayout(self.categories_page)
        category_layout.setContentsMargins(0, 0, 0, 0)
        grid = QGridLayout()
        grid.setSpacing(px(18))
        self.cards = []
        icons = {"Personal": "◈", "Hardware": "▣", "Sistema": "⚙", "Otros": "•••"}
        for i, group in enumerate(self.groups):
            card = MediaCard(icons.get(group, "▣"), group, "Ajustes de XFCE")
            card.set_responsive_scale(self.scale)
            card.setFixedSize(px(260), px(190))
            card.clicked.connect(lambda i=i: self.open_category(i))
            grid.addWidget(card, i // 4, i % 4)
            self.cards.append(card)
        grid.setColumnStretch(4, 1)
        category_layout.addLayout(grid)
        category_layout.addStretch(1)
        self.pages.addWidget(self.categories_page)
        self.tools_page = QWidget()
        tools_layout = QVBoxLayout(self.tools_page)
        tools_layout.setContentsMargins(0, 0, 0, 0)
        self.tools = QListWidget()
        self.tools.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tools.setProperty("chosen", True)
        tools_layout.addWidget(self.tools)
        self.tools.itemClicked.connect(lambda _: self.open_tool())
        self.pages.addWidget(self.tools_page)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        layout.addWidget(self.hint)
        self.show_categories()

    def show_categories(self):
        self.pages.setCurrentWidget(self.categories_page)
        self.title.setText("Ajustes del sistema")
        self.subtitle.setText("Selecciona una categoría de XFCE")
        self.header.findChild(QLabel, "eyebrow").setText("MEDIA  /  AJUSTES DEL SISTEMA")
        self.hint.setText("◀ ▶ / ELEGIR   ·   A / ABRIR   ·   B / VOLVER")
        for i, card in enumerate(self.cards):
            card.set_focused(i == self.index)

    def open_category(self, index):
        if not 0 <= index < len(self.groups):
            return
        self.index = index
        group = self.groups[index]
        self.title.setText(group)
        self.subtitle.setText("Selecciona un ajuste de XFCE")
        self.header.findChild(QLabel, "eyebrow").setText("MEDIA  /  AJUSTES DEL SISTEMA  /  " + group.upper())
        self.tools.clear()
        self.tools.addItems([name for name, _ in self.catalog[group]])
        self.tools.setCurrentRow(0)
        self.pages.setCurrentWidget(self.tools_page)
        self.hint.setText("▲ ▼ / ELEGIR   ·   A / ABRIR   ·   B / VOLVER")

    def move_focus(self, dx, dy):
        if self.pages.currentWidget() is self.categories_page:
            if dx and self.cards:
                self.index = max(0, min(len(self.cards) - 1, self.index + dx))
                self.show_categories()
        elif dy and self.tools.count():
            self.tools.setCurrentRow(max(0, min(self.tools.count() - 1, self.tools.currentRow() + dy)))

    def activate_focused(self):
        if self.pages.currentWidget() is self.categories_page:
            self.open_category(self.index)
        else:
            self.open_tool()

    def open_tool(self):
        index = self.tools.currentRow()
        if not 0 <= index < len(self.catalog.get(self.groups[self.index], [])):
            return
        desktop_id = self.catalog[self.groups[self.index]][index][1]
        self.close()
        self.host.open_desktop_application(lambda: self.host.service.launch(["gtk-launch", desktop_id]))

    def go_back(self):
        if self.pages.currentWidget() is self.tools_page:
            self.show_categories()
        else:
            self.close()

    def keyPressEvent(self, event):
        directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                      Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if event.key() in directions:
            self.move_focus(*directions[event.key()])
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate_focused()
        elif event.key() == Qt.Key.Key_Escape:
            self.go_back()
        else:
            super().keyPressEvent(event)
            return
        event.accept()
