from pathlib import Path
import shlex
from uuid import uuid4

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)
from .icon_picker import IconPicker
from .brand_icons import BRANDS, brand_icon
from .section_header import SectionHeader
from .accent import tile_icon
from .responsive import scale_stylesheet
from .transitions import enable_page_fades


class TileManager(QDialog):
    """Controller-friendly editor hosted inside the main window."""

    saveRequested = Signal()

    def __init__(self, items, parent):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setObjectName("root")
        self.items = [dict(item) for item in items]
        self.scale = parent._scale or 1
        self.layout_config = parent.layout_config
        self.setStyleSheet(scale_stylesheet(parent._base_stylesheet, self.scale))
        outer = QVBoxLayout(self)
        margins = self.layout_config.get("margins", {})
        outer.setContentsMargins(*(round(margins.get(k, v)*self.scale) for k,v in
                                    zip(("left","top","right","bottom"), (64,44,64,34))))
        outer.setSpacing(round(self.layout_config.get("outer_spacing", 26)*self.scale))
        self.pages = QStackedWidget()
        outer.addWidget(self.pages)
        self.controls = []
        self.index = 0
        self.edit_index = -1
        self.draft = {}
        self.save_problem_page = None
        self.make_list()
        self.make_editor()
        self.make_browser()
        self.make_icon_picker()
        enable_page_fades(self.pages)
        for widget in self.findChildren(QWidget):
            widget.installEventFilter(self)
        self.show_page(self.list_page, self.list_controls)

    def page(self, title, detail):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(round(self.layout_config.get("section_spacing", 22)*self.scale))
        layout.addWidget(SectionHeader("MEDIA  /  GESTIONAR TILES",
                         round(self.layout_config.get("header_height", 114)*self.scale)))
        heading = QVBoxLayout()
        heading.setSpacing(round(5*self.scale))
        for text, name in ((title, "title"), (detail, "subtitle")):
            label = QLabel(text)
            label.setObjectName(name)
            heading.addWidget(label)
        layout.addLayout(heading)
        self.pages.addWidget(page)
        return page, layout

    def button(self, text, callback):
        button = QPushButton(text)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(callback)
        return button

    def show_page(self, page, controls):
        self.pages.setCurrentWidget(page)
        self.controls = controls
        self.index = 0
        self.mark()

    def mark(self):
        for i, widget in enumerate(self.controls):
            widget.setProperty("chosen", i == self.index)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        if self.controls:
            self.controls[self.index].setFocus(Qt.FocusReason.OtherFocusReason)

    def make_list(self):
        self.list_page, layout = self.page("Gestionar tiles", "Selecciona un tile o añade uno nuevo")
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        layout.addLayout(row)
        buttons = []
        for text, action in (("Añadir", self.add), ("Editar", self.edit),
                             ("Eliminar", self.ask_delete), ("Guardar cambios", lambda: self.saveRequested.emit()),
                             ("Cancelar", self.reject)):
            b = self.button(text, action)
            row.addWidget(b)
            buttons.append(b)
        self.list_controls = [self.list, *buttons]
        self.list.currentRowChanged.connect(self.update_lock)
        self.refresh()

    def locked(self, index):
        return (0 <= index < len(self.items) and self.items[index].get("type") == "builtin"
                and self.items[index].get("value") in ("bluetooth", "desktop"))

    def update_lock(self, row):
        locked = self.locked(row)
        for button in (self.list_controls[2], self.list_controls[3]):
            button.setEnabled(not locked)
            button.setToolTip("Tile integrado protegido" if locked else "")


    def refresh(self):
        self.list.clear()
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QListWidgetItem
        self.list.setIconSize(QSize(40, 40))
        for index, item in enumerate(self.items):
            protected = self.locked(index)
            name = item["name"] + (" · Protegido" if protected else "")
            if item.get("icon") in BRANDS:
                icon = tile_icon("", item["icon"])
            elif item.get("type") == "builtin" and item.get("value") == "bluetooth":
                source = QIcon(str(Path(__file__).resolve().parents[1] / "assets/bluetooth.svg"))
                from PySide6.QtGui import QPixmap, QPainter, QColor
                from .accent import accent_color
                pix = source.pixmap(34, 34)
                painter = QPainter(pix)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
                painter.fillRect(pix.rect(), QColor(accent_color()))
                painter.end()
                icon = QIcon(pix)
            else:
                icon = tile_icon(item.get("icon", "▣"))
            self.list.addItem(QListWidgetItem(icon, name))
        if self.items:
            self.list.setCurrentRow(max(0, min(self.edit_index, len(self.items)-1)))

    def make_editor(self):
        self.editor, layout = self.page("Editar tile", "Selecciona un campo para escribir")
        self.fields = {}
        controls = []
        for key, label in (("name","Nombre"), ("description","Descripción"),
                           ("icon","Icono"), ("value","Comando o ejecutable")):
            b = self.button(label, lambda checked=False, k=key: self.write_field(k))
            self.fields[key] = b
            layout.addWidget(b)
            controls.append(b)
        self.kind = self.button("Tipo: comando", self.toggle_kind)
        self.browse = self.button("Explorar ejecutables", self.open_browser)
        self.background = QCheckBox("Mantener Media Center de fondo")
        self.kiosk = QCheckBox("Kiosco web (WPE/Cog)")
        layout.addWidget(self.kind)
        layout.addWidget(self.browse)
        layout.addWidget(self.background)
        layout.addWidget(self.kiosk)
        self.command_error = QLabel()
        self.command_error.setWordWrap(True)
        self.command_error.hide()
        layout.addWidget(self.command_error)
        row = QHBoxLayout()
        layout.addLayout(row)
        save = self.button("Aceptar", self.save_edit)
        cancel = self.button("Cancelar", self.back_to_list)
        row.addWidget(save)
        row.addWidget(cancel)
        layout.addStretch(1)
        self.editor_controls = controls + [self.kind, self.browse, self.background, self.kiosk, save, cancel]

    def add(self):
        self.edit_index = -1
        self.draft = {"id": f"custom-{uuid4().hex}", "name": "", "description": "",
                      "icon": "▣", "type": "command", "value": "", "background": False}
        self.open_editor()

    def edit(self):
        self.edit_index = self.list.currentRow()
        if self.edit_index < 0 or self.locked(self.edit_index):
            return
        self.draft = dict(self.items[self.edit_index])
        self.open_editor()

    def open_editor(self):
        self.update_fields()
        self.kind.setEnabled(self.draft.get("type") != "builtin")
        self.fields["value"].setEnabled(self.draft.get("type") != "builtin")
        self.background.setChecked(self.draft.get("background", self.draft.get("value") == "moonlight"))
        self.kiosk.setChecked(self.draft.get("kiosk", False))
        self.show_page(self.editor, self.editor_controls)

    def update_fields(self):
        self.command_error.hide()
        for key, label in (("name","Nombre"), ("description","Descripción"),
                           ("icon","Icono"), ("value","Acción")):
            self.fields[key].setText(f"{label}  ·  {BRANDS.get(self.draft.get(key), self.draft.get(key, ''))}")
        self.kind.setText("Tipo  ·  " + self.draft.get("type","command"))

    def toggle_kind(self):
        kinds = ["command", "executable"]
        old = self.draft.get("type", "command")
        self.draft["type"] = kinds[(kinds.index(old)+1) % len(kinds)] if old in kinds else "command"
        self.update_fields()

    def save_edit(self):
        value = self.draft.get("value", "")
        self.command_error.hide()
        if self.draft.get("type") == "command" and not self.kiosk.isChecked():
            try:
                argv = shlex.split(value)
            except ValueError:
                message = "Comando inválido. Revisa las comillas y las barras invertidas."
            else:
                message = ""
                if not argv or not argv[0] or "\0" in value:
                    message = "Introduce un comando válido."
            if message:
                self.command_error.setText(message)
                self.command_error.show()
                self.index = self.controls.index(self.fields["value"])
                self.mark()
                return
        if not self.draft.get("name", "").strip() or not value.strip():
            return
        self.draft["background"] = self.background.isChecked()
        self.draft["kiosk"] = self.kiosk.isChecked()
        if self.edit_index < 0:
            self.items.append(self.draft)
            self.edit_index = len(self.items)-1
        else:
            self.items[self.edit_index] = self.draft
        self.back_to_list()

    def back_to_list(self):
        self.refresh()
        self.show_page(self.list_page, self.list_controls)

    def show_save_problem(self, title, detail, reload=None):
        if self.save_problem_page is not None:
            self.pages.removeWidget(self.save_problem_page)
            self.save_problem_page.deleteLater()
        self.save_problem_page, layout = self.page(title, detail)
        keep = self.button("Volver a mis cambios", self.back_to_list)
        layout.addWidget(keep)
        controls = [keep]
        if reload is not None:
            reload_button = self.button("Descartar y recargar", reload)
            layout.addWidget(reload_button)
            controls.append(reload_button)
        layout.addStretch(1)
        self.show_page(self.save_problem_page, controls)

    def ask_delete(self):
        if self.list.currentRow() < 0 or self.locked(self.list.currentRow()) or len(self.items) <= 1:
            return
        self.confirm_page, layout = self.page("Eliminar tile", "¿Quieres eliminar el tile seleccionado?")
        yes = self.button("Eliminar", self.delete)
        no = self.button("Cancelar", self.back_to_list)
        layout.addWidget(yes)
        layout.addWidget(no)
        layout.addStretch(1)
        self.show_page(self.confirm_page, [no, yes])

    def delete(self):
        if self.locked(self.list.currentRow()):
            return
        self.items.pop(self.list.currentRow())
        self.edit_index = 0
        self.back_to_list()

    def make_browser(self):
        self.browser, layout = self.page("Explorar archivos", "Abre una carpeta o selecciona un archivo")
        self.path_label = QLabel()
        layout.addWidget(self.path_label)
        self.files = QListWidget()
        layout.addWidget(self.files, 1)
        self.files.itemDoubleClicked.connect(lambda _: self.open_file())
        row = QHBoxLayout()
        layout.addLayout(row)
        buttons = []
        for text, action in (("Abrir carpeta", self.open_file), ("Elegir archivo", self.choose_file),
                             ("Volver", lambda: self.show_page(self.editor, self.editor_controls))):
            b = self.button(text, action)
            row.addWidget(b)
            buttons.append(b)
        self.browser_controls = [self.files, *buttons]

    def open_browser(self):
        self.directory = Path.home()
        self.refresh_files()
        self.show_page(self.browser, self.browser_controls)

    def refresh_files(self):
        self.path_label.setText(str(self.directory))
        self.files.clear()
        self.paths = [self.directory.parent]
        self.files.addItem("▣  ..")
        try:
            entries = sorted(self.directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            for path in entries:
                if path.name.startswith("."):
                    continue
                self.paths.append(path)
                self.files.addItem(("▣  " if path.is_dir() else "▸  ") + path.name)
        except OSError:
            pass
        self.files.setCurrentRow(0)

    def open_file(self):
        i = self.files.currentRow()
        if i >= 0 and self.paths[i].is_dir():
            self.directory = self.paths[i]
            self.refresh_files()
        else:
            self.choose_file()

    def choose_file(self):
        i = self.files.currentRow()
        if i >= 0 and self.paths[i].is_file():
            self.draft.update(type="executable", value=str(self.paths[i]))
            self.update_fields()
            self.show_page(self.editor, self.editor_controls)

    def write_field(self, key):
        if key == "icon":
            self.icon_picker.index = -2
            self.icon_picker.in_grid = False
            self.icon_picker.mark()
            self.show_page(self.icon_page, [self.icon_picker])
            return
        self.field_key = key
        titles = {"name": "Nombre", "description": "Descripción", "icon": "Icono", "value": "Comando o ejecutable"}
        self.window().open_text_keyboard(self.draft.get(key, ""), titles.get(key, "Escribir"), self.accept_field)

    def accept_field(self, value):
        self.draft[self.field_key] = value
        self.update_fields()

    def make_icon_picker(self):
        self.icon_page, layout = self.page("Seleccionar icono", "Elige un símbolo o emoji")
        self.icon_picker = IconPicker(scale=self.scale)
        self.icon_picker.selected.connect(self.select_icon)
        layout.addWidget(self.icon_picker, 1)

    def select_icon(self, symbol):
        self.draft["icon"] = symbol
        self.update_fields()
        self.show_page(self.editor, self.editor_controls)

    def move_focus(self, dx, dy):
        if self.pages.currentWidget() is self.icon_page:
            self.icon_picker.move_focus(dx, dy)
            return
        if not self.controls:
            return
        if self.controls[self.index] in (self.list, self.files) and dy:
            widget = self.controls[self.index]
            row = widget.currentRow()
            if dy > 0 and row == widget.count()-1:
                self.index = min(self.index+1, len(self.controls)-1)
            else:
                widget.setCurrentRow(max(0, min(widget.count()-1, row+dy)))
        else:
            self.index = max(0, min(len(self.controls)-1, self.index+(dx or dy)))
        self.mark()

    def activate_focused(self):
        if self.pages.currentWidget() is self.icon_page:
            self.icon_picker.activate_focused()
            return
        widget = self.controls[self.index]
        if widget is self.list:
            self.edit()
        elif widget is self.files:
            self.open_file()
        elif isinstance(widget, QCheckBox):
            widget.toggle()
        else:
            widget.click()

    def go_back(self):
        page = self.pages.currentWidget()
        if page in (self.browser, self.icon_page):
            self.show_page(self.editor, self.editor_controls)
        elif page is self.list_page:
            self.reject()
        else:
            self.back_to_list()

    def keyPressEvent(self, event):
        keys = {Qt.Key.Key_Left: (-1,0), Qt.Key.Key_Right: (1,0),
                Qt.Key.Key_Up: (0,-1), Qt.Key.Key_Down: (0,1)}
        if event.key() in keys:
            self.move_focus(*keys[event.key()])
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.activate_focused()
        elif event.key() == Qt.Key.Key_Escape:
            self.go_back()
        else:
            super().keyPressEvent(event)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.MouseButtonPress and watched in self.controls:
            self.index = self.controls.index(watched)
            self.mark()
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up,
                               Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter,
                               Qt.Key.Key_Escape):
                self.keyPressEvent(event)
                return True
        return super().eventFilter(watched, event)
