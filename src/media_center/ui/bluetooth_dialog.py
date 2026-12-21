import subprocess
import json
from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QLabel, QListWidget, QPushButton, QHBoxLayout, QVBoxLayout, QStackedWidget, QLineEdit
import dbus
from ..services.bluetooth import BluetoothService, Rejected
from .accent import themed_stylesheet
from .responsive import scale_stylesheet
from .transitions import enable_page_fades


class BluetoothDialog(QWidget):
    closed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet(scale_stylesheet(themed_stylesheet("""
            QListWidget, QPushButton { background: rgba(57,68,84,163); color: #eef1f7;
                border: 2px solid #536585; border-radius: 10px; padding: 10px; font-size: 19px; }
            QPushButton[focused="true"], QListWidget::item:selected { background: #252f43; border: 2px solid #91adff; }
        """), parent._scale or 1))
        self.service = BluetoothService(self)
        self.service.changed.connect(self.refresh)
        self.service.error.connect(self.status_error)
        self.service.prompt.connect(self.pairing_prompt)
        self.cancel_prompt = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        enable_page_fades(self.stack)
        outer.addWidget(self.stack)
        home = QWidget()
        self.stack.addWidget(home)
        layout = QVBoxLayout(home)
        layout.setContentsMargins(64, 44, 64, 34)
        brand = QLabel("MEDIA  /  BLUETOOTH")
        brand.setObjectName("eyebrow")
        layout.addWidget(brand)
        title = QLabel("Bluetooth")
        title.setObjectName("title")
        layout.addWidget(title)
        self.status = QLabel()
        self.status.setObjectName("subtitle")
        layout.addWidget(self.status)
        self.devices = QListWidget()
        self.devices.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.devices, 1)
        self.devices.currentRowChanged.connect(lambda _: self.update_actions())
        self.actions = []
        self.rows = []
        self.focus = 0
        self.action_index = 0
        self.on_actions = False
        for labels in (("Buscar", "Encendido", "Visible"), ("Conectar", "Emparejar", "Confiar"),
                       ("Bloquear", "Renombrar", "Información"), ("Eliminar", "Enviar archivo", "Volver"),
                       ("Servicios", "Adaptador", "Nombre del adaptador"),
                       ("Perfil de audio", "Red Bluetooth", "Información adaptador")):
            row = QHBoxLayout()
            for label in labels:
                button = QPushButton(label)
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                index = len(self.actions)
                button.clicked.connect(lambda checked=False, i=index: self.run_action(i))
                row.addWidget(button)
                self.actions.append(button)
            layout.addLayout(row)
        self.hint = QLabel("↑ ↓ / DISPOSITIVOS   ·   → / ACCIONES   ·   A / ABRIR   ·   B / VOLVER")
        self.hint.setObjectName("hint")
        layout.addWidget(self.hint)
        self.detail = QWidget()
        detail_layout = QVBoxLayout(self.detail)
        detail_layout.setContentsMargins(64, 44, 64, 34)
        brand = QLabel("MEDIA  /  BLUETOOTH")
        brand.setObjectName("eyebrow")
        detail_layout.addWidget(brand)
        self.detail_title = QLabel()
        self.detail_title.setObjectName("title")
        detail_layout.addWidget(self.detail_title)
        self.detail_text = QLineEdit()
        self.detail_text.returnPressed.connect(self.detail_activate)
        detail_layout.addWidget(self.detail_text)
        self.detail_list = QListWidget()
        self.detail_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        detail_layout.addWidget(self.detail_list, 1)
        self.detail_list.itemClicked.connect(lambda _: self.detail_activate())
        hint = QLabel("↑ ↓ / ELEGIR   ·   A / ACEPTAR   ·   B / VOLVER")
        hint.setObjectName("hint")
        detail_layout.addWidget(hint)
        self.stack.addWidget(self.detail)
        self.text_callback = None
        self.detail_callback = None

    def choose(self, title, values, callback=None, text=None):
        self.detail_title.setText(title)
        self.detail_text.setVisible(text is not None)
        if text is not None:
            self.detail_text.setText(text)
            self.detail_text.setFocus()
        self.detail_list.clear()
        self.detail_list.addItems([str(v) for v in values])
        self.detail_list.setCurrentRow(0)
        self.detail_callback = callback
        self.stack.setCurrentWidget(self.detail)
        if text is not None:
            self.detail_text.setFocus()

    def detail_activate(self):
        item = self.detail_list.currentItem()
        if item is None:
            return
        value = item.text()
        callback = self.detail_callback
        self.stack.setCurrentIndex(0)
        if callback:
            callback(value)

    def info(self, title, values):
        self.choose(title, list(values) + ["Volver"])

    def edit_name(self, title, initial, callback):
        self.text_callback = callback
        self.window().open_text_keyboard(initial, title, self.accept_text, self.cancel_text)

    def accept_text(self, value):
        callback, self.text_callback = self.text_callback, None
        if callback:
            callback(value.strip())

    def cancel_text(self):
        self.text_callback = None
        if self.cancel_prompt:
            self.cancel_prompt()
            self.cancel_prompt = None

    def pairing_prompt(self, request):
        title, kind, reply, error = request
        if kind == "display":
            self.info(title, ["Esperando confirmación del dispositivo"])
            return
        self.cancel_prompt = lambda: error(Rejected("Solicitud cancelada"))
        if kind == "confirm":
            def confirm(value):
                self.cancel_prompt = None
                reply() if value == "Aceptar" else error(Rejected("Solicitud rechazada"))
            self.choose(title, ["Rechazar", "Aceptar"], confirm)
        else:
            def submit(value):
                self.cancel_prompt = None
                if kind == "passkey":
                    reply(int(value)) if value.isdigit() and int(value) <= 999999 else error(Rejected("Código inválido"))
                else:
                    reply(value) if value else error(Rejected("PIN vacío"))
            self.edit_name(title, "", submit)
            self.cancel_prompt = lambda: error(Rejected("Solicitud cancelada"))

    def open_session(self):
        self.stack.setCurrentIndex(0)
        self.on_actions = False
        self.action_index = 0
        self.show()
        self.raise_()
        self.service.start()
        self.highlight()

    def status_error(self, message):
        self.status.setText(message)

    def refresh(self):
        selected = self.path()
        self.devices.blockSignals(True)
        self.devices.clear()
        self.rows = list(self.service.devices)
        for path in self.rows:
            d = self.service.devices[path]
            flags = " · ".join(label for key, label in (("Connected", "Conectado"), ("Paired", "Emparejado"),
                ("Trusted", "Fiable"), ("Blocked", "Bloqueado")) if d.get(key))
            self.devices.addItem(f'{d.get("Alias", d.get("Address", path))}   {flags}')
        self.devices.setCurrentRow(self.rows.index(selected) if selected in self.rows else (0 if self.rows else -1))
        self.devices.blockSignals(False)
        p = self.service.properties
        self.status.setText(f'{p.get("Alias", "Adaptador")} · {"Encendido" if p.get("Powered") else "Apagado"}'
                            f' · {"Buscando" if p.get("Discovering") else "En espera"}')
        self.update_actions()

    def path(self):
        i = self.devices.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None

    def update_actions(self):
        d = self.service.devices.get(self.path(), {})
        self.actions[0].setText("Detener búsqueda" if self.service.scanning else "Buscar")
        self.actions[3].setText("Desconectar" if d.get("Connected") else "Conectar")
        self.actions[4].setText("Desemparejar" if d.get("Paired") else "Emparejar")
        self.actions[5].setText("Quitar confianza" if d.get("Trusted") else "Confiar")
        self.actions[6].setText("Desbloquear" if d.get("Blocked") else "Bloquear")
        for i in (*range(3, 11), 12, 15, 16):
            self.actions[i].setEnabled(bool(d))
        self.highlight()

    def highlight(self):
        for i, button in enumerate(self.actions):
            button.setProperty("focused", self.on_actions and i == self.action_index)
            button.style().unpolish(button)
            button.style().polish(button)

    def move_focus(self, dx, dy):
        if self.stack.currentWidget() is self.detail:
            row = self.detail_list.currentRow()
            self.detail_list.setCurrentRow(max(0, min(self.detail_list.count()-1, row + (dy or dx))))
            return
        if not self.on_actions:
            if dy and self.rows:
                self.devices.setCurrentRow(max(0, min(len(self.rows)-1, self.devices.currentRow()+dy)))
            if dx > 0 or dy > 0 and not self.rows:
                self.on_actions = True
        elif dx < 0 and self.action_index % 3 == 0:
            self.on_actions = False
        else:
            self.action_index = max(0, min(len(self.actions)-1, self.action_index + dx + dy*3))
        self.highlight()

    def activate_focused(self):
        if self.stack.currentWidget() is self.detail:
            self.detail_activate()
            return
        if self.on_actions:
            self.run_action(self.action_index)
        else:
            self.on_actions = True
            self.highlight()

    def run_action(self, i):
        s = self.service
        path = self.path()
        d = s.devices.get(path, {})
        if i == 11:
            self.go_back()
        elif i == 0:
            s.discover()
        elif i in (1, 2):
            key = "Powered" if i == 1 else "Discoverable"
            s.set_property(s.adapter, "org.bluez.Adapter1", key, dbus.Boolean(not pbool(s.properties.get(key))))
        elif i == 13:
            if s.adapters:
                def select_adapter(choice):
                    s.stop()
                    s.adapter = choice
                    s.start()
                    self.refresh()
                self.choose("Seleccionar adaptador", s.adapters, select_adapter)
        elif i == 14:
            self.edit_name("Nombre del adaptador", str(s.properties.get("Alias", "")),
                           lambda name: s.set_property(s.adapter, "org.bluez.Adapter1", "Alias", dbus.String(name)) if name else None)
        elif i == 17:
            self.info("Información del adaptador", (f"{k}: {v}" for k, v in s.properties.items()))
        elif not path:
            return
        elif i == 3:
            s.call(path, "org.bluez.Device1", "Disconnect" if d.get("Connected") else "Connect")
        elif i in (4, 9):
            if i == 9 or d.get("Paired"):
                self.choose("¿Eliminar el emparejamiento y los datos?", ["Cancelar", "Eliminar"],
                            lambda value: s.call(s.adapter, "org.bluez.Adapter1", "RemoveDevice", dbus.ObjectPath(path)) if value == "Eliminar" else None)
            else:
                s.pair(path)
        elif i in (5, 6):
            key = "Trusted" if i == 5 else "Blocked"
            s.set_property(path, "org.bluez.Device1", key, dbus.Boolean(not pbool(d.get(key))))
        elif i == 7:
            self.edit_name("Renombrar dispositivo", str(d.get("Alias", "")),
                           lambda name: s.set_property(path, "org.bluez.Device1", "Alias", dbus.String(name)) if name else None)
        elif i == 8:
            self.info("Información del dispositivo", (f"{k}: {v}" for k, v in d.items()))
        elif i == 10:
            self.browse_files(Path.home(), str(d.get("Address")))
        elif i == 12:
            uuids = [str(u) for u in d.get("UUIDs", [])]
            if not uuids:
                self.info("Servicios", ["El dispositivo no anuncia servicios."])
                return
            self.choose("Servicio Bluetooth", uuids, lambda uuid:
                self.choose("Acción del servicio", ["Conectar", "Desconectar"], lambda action:
                    s.call(path, "org.bluez.Device1", "ConnectProfile" if action == "Conectar" else "DisconnectProfile", uuid)))
        elif i == 15:
            try:
                cards = json.loads(subprocess.check_output(["pactl", "-f", "json", "list", "cards"], text=True, timeout=3))
                address = str(d.get("Address", "")).replace(":", "_").lower()
                card = next((c for c in cards if address and address in str(c).lower()), None)
                if not card:
                    self.status_error("Conecta primero un dispositivo de audio.")
                    return
                profiles = card.get("profiles", {})
                names = [name for name, info in profiles.items() if info.get("available") != "no"]
                self.choose("Perfil de audio", names, lambda profile:
                    subprocess.run(["pactl", "set-card-profile", str(card["name"]), profile], check=False, timeout=5))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                self.status_error(str(exc))
        elif i == 16:
            self.choose("Red Bluetooth", ["Conectar PAN", "Desconectar PAN"], lambda action:
                s.call(path, "org.bluez.Network1", "Connect" if action == "Conectar PAN" else "Disconnect",
                       *(["nap"] if action == "Conectar PAN" else [])))

    def go_back(self):
        if self.stack.currentWidget() is self.detail:
            if self.cancel_prompt:
                self.cancel_prompt()
                self.cancel_prompt = None
            self.stack.setCurrentIndex(0)
            return
        self.service.stop()
        self.closed.emit()

    def browse_files(self, folder, address):
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError as exc:
            self.status_error(str(exc))
            return
        labels = ["↑ Carpeta superior"] + [("▸ " if p.is_dir() else "") + p.name for p in entries]
        def selected(label):
            if label == labels[0]:
                self.browse_files(folder.parent, address)
                return
            path = entries[labels.index(label)-1]
            if path.is_dir():
                self.browse_files(path, address)
            elif path.is_file():
                self.choose("Enviar " + path.name + "?", ["Cancelar", "Enviar"], lambda answer:
                    self.service.send_file(address, path)
                    if answer == "Enviar" else None)
        self.choose(str(folder), labels, selected)

def pbool(value):
    return bool(value)
