import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
from PySide6.QtCore import QObject, QTimer, Signal


class BluetoothService(QObject):
    changed = Signal()
    error = Signal(str)
    prompt = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        DBusGMainLoop(set_as_default=True)
        self.bus = None
        self.agent = None
        self.transfer = None
        self.obex_session = None
        self.obex = None
        self.adapter = None
        self.adapters = []
        self.scanning = False
        self.devices = {}
        self.properties = {}
        self.context = GLib.MainContext.default()
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.pump)

    def start(self):
        try:
            self.bus = dbus.SystemBus()
            self.refresh()
            self.timer.start()
        except dbus.DBusException as exc:
            self.error.emit(str(exc))

    def pump(self):
        for _ in range(50):
            if not self.context.pending():
                break
            self.context.iteration(False)
        self.refresh()
        if self.transfer and self.obex:
            try:
                props = dbus.Interface(self.obex.get_object("org.bluez.obex", self.transfer),
                                       "org.freedesktop.DBus.Properties").GetAll("org.bluez.obex.Transfer1", timeout=1)
                status = str(props.get("Status", ""))
                if status in ("complete", "error"):
                    self.error.emit("Transferencia completada." if status == "complete" else "Error de transferencia.")
                    self.finish_transfer()
            except dbus.DBusException as exc:
                self.error.emit(str(exc))
                self.finish_transfer()

    def send_file(self, address, filename):
        try:
            self.obex = dbus.SessionBus()
            client = dbus.Interface(self.obex.get_object("org.bluez.obex", "/org/bluez/obex"), "org.bluez.obex.Client1")
            def created(session):
                self.obex_session = session
                push = dbus.Interface(self.obex.get_object("org.bluez.obex", session), "org.bluez.obex.ObjectPush1")
                def sent(transfer, props):
                    self.transfer = transfer
                    self.error.emit("Transferencia iniciada.")
                push.SendFile(str(filename), reply_handler=sent, error_handler=failed, timeout=90)
            def failed(exc):
                self.error.emit(str(exc))
                self.finish_transfer()
            client.CreateSession(address, dbus.Dictionary({"Target": "opp"}, signature="sv"),
                                 reply_handler=created, error_handler=failed, timeout=90)
        except dbus.DBusException as exc:
            self.error.emit(str(exc))

    def finish_transfer(self):
        if self.obex and self.obex_session:
            try:
                dbus.Interface(self.obex.get_object("org.bluez.obex", "/org/bluez/obex"),
                               "org.bluez.obex.Client1").RemoveSession(self.obex_session, timeout=2)
            except dbus.DBusException:
                pass
        self.transfer = self.obex_session = self.obex = None

    def refresh(self):
        try:
            objects = dbus.Interface(self.bus.get_object("org.bluez", "/"),
                                     "org.freedesktop.DBus.ObjectManager").GetManagedObjects(timeout=2)
            adapters = [(str(p), v["org.bluez.Adapter1"]) for p, v in objects.items()
                        if "org.bluez.Adapter1" in v]
            self.adapters = [p for p, _ in adapters]
            selected = next(((p, props) for p, props in adapters if p == self.adapter), None)
            self.adapter, self.properties = selected or (adapters[0] if adapters else (None, {}))
            devices = {str(p): dict(v["org.bluez.Device1"]) for p, v in objects.items()
                       if "org.bluez.Device1" in v and str(v["org.bluez.Device1"].get("Adapter")) == self.adapter}
            old = (self.devices, getattr(self, "_last_props", {}))
            self.devices = devices
            self._last_props = dict(self.properties)
            if old != (devices, self._last_props):
                self.changed.emit()
        except dbus.DBusException as exc:
            self.error.emit(str(exc))

    def iface(self, path, interface):
        return dbus.Interface(self.bus.get_object("org.bluez", path), interface)

    def call(self, path, interface, method, *args):
        if not self.bus or not path:
            self.error.emit("No hay adaptador Bluetooth disponible.")
            return
        try:
            getattr(self.iface(path, interface), method)(
                *args, reply_handler=lambda *a: self.refresh(),
                error_handler=lambda exc: self.error.emit(str(exc)), timeout=90)
        except dbus.DBusException as exc:
            self.error.emit(str(exc))

    def set_property(self, path, interface, name, value):
        if not self.bus or not path:
            return
        try:
            self.iface(path, "org.freedesktop.DBus.Properties").Set(
                interface, name, value, reply_handler=lambda *a: self.refresh(),
                error_handler=lambda exc: self.error.emit(str(exc)))
        except dbus.DBusException as exc:
            self.error.emit(str(exc))

    def discover(self):
        if not self.adapter:
            return
        self.call(self.adapter, "org.bluez.Adapter1", "StopDiscovery" if self.scanning else "StartDiscovery")
        self.scanning = not self.scanning

    def pair(self, path):
        try:
            if self.agent is None:
                self.agent = PairingAgent(self.bus, self)
                self.iface("/org/bluez", "org.bluez.AgentManager1").RegisterAgent(
                    self.agent.path, "KeyboardDisplay", timeout=3)
            self.call(path, "org.bluez.Device1", "Pair")
        except dbus.DBusException as exc:
            self.error.emit(str(exc))

    def stop(self):
        self.finish_transfer()
        if self.agent is not None:
            try:
                self.iface("/org/bluez", "org.bluez.AgentManager1").UnregisterAgent(self.agent.path, timeout=2)
            except dbus.DBusException:
                pass
            self.agent.remove_from_connection()
            self.agent = None
        if self.scanning and self.adapter:
            try:
                self.iface(self.adapter, "org.bluez.Adapter1").StopDiscovery(timeout=2)
            except dbus.DBusException:
                pass
        self.scanning = False
        self.timer.stop()
        self.bus = None


class Rejected(dbus.DBusException):
    _dbus_error_name = "org.bluez.Error.Rejected"


class PairingAgent(dbus.service.Object):
    path = "/org/mediacenter/PairingAgent"

    def __init__(self, bus, service):
        super().__init__(bus, self.path)
        self.service = service

    def ask(self, title, kind, reply, error):
        self.service.prompt.emit((title, kind, reply, error))

    @dbus.service.method("org.bluez.Agent1", in_signature="ou", out_signature="", async_callbacks=("reply", "error"))
    def RequestConfirmation(self, device, passkey, reply, error):
        self.ask(f"Confirmar código {int(passkey):06d} · {device}", "confirm", reply, error)

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="s", async_callbacks=("reply", "error"))
    def RequestPinCode(self, device, reply, error):
        self.ask("Introducir PIN", "pin", reply, error)

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="u", async_callbacks=("reply", "error"))
    def RequestPasskey(self, device, reply, error):
        self.ask("Introducir código", "passkey", reply, error)

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="", async_callbacks=("reply", "error"))
    def RequestAuthorization(self, device, reply, error):
        self.ask(f"Autorizar dispositivo {device}", "confirm", reply, error)

    @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="", async_callbacks=("reply", "error"))
    def AuthorizeService(self, device, uuid, reply, error):
        self.ask(f"Autorizar servicio {uuid}", "confirm", reply, error)

    @dbus.service.method("org.bluez.Agent1", in_signature="ouq", out_signature="")
    def DisplayPasskey(self, device, passkey, entered):
        self.service.prompt.emit((f"Código: {int(passkey):06d}", "display", None, None))

    @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
    def DisplayPinCode(self, device, pin):
        self.service.prompt.emit((f"PIN: {pin}", "display", None, None))

    @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
    def Cancel(self):
        pass

    @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
    def Release(self):
        pass
