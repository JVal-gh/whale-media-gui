"""BlueZ controller handover. Run in a separate process to keep the UI responsive."""
import json
import re
import sys
import time
from pathlib import Path

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

BLUEZ = "org.bluez"
DEVICE = "org.bluez.Device1"
ADAPTER = "org.bluez.Adapter1"
PROPS = "org.freedesktop.DBus.Properties"
AGENT_PATH = "/org/whale/ControllerSwitchAgent"


def report(kind, **values):
    print(json.dumps({"kind": kind, **values}), flush=True)


def pump(seconds):
    context = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while context.pending():
            context.iteration(False)
        time.sleep(0.03)


def has_input(address):
    for event in Path("/sys/class/input").glob("event*"):
        try:
            if (event / "device/uniq").read_text().strip().lower() == address.lower():
                return True
        except OSError:
            pass
    return False


class Agent(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, AGENT_PATH)
        self.target = None

    def allow(self, device):
        if str(device) != self.target:
            raise dbus.exceptions.DBusException("Unexpected device", name="org.bluez.Error.Rejected")

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="")
    def RequestAuthorization(self, device):
        self.allow(device)

    @dbus.service.method("org.bluez.Agent1", in_signature="ou", out_signature="")
    def RequestConfirmation(self, device, passkey):
        self.allow(device)

    @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
    def AuthorizeService(self, device, uuid):
        self.allow(device)

    @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
    def Cancel(self):
        pass

    @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
    def Release(self):
        pass


def main(old_address):
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()

    def iface(path, name):
        return dbus.Interface(bus.get_object(BLUEZ, path), name)

    def objects():
        return iface("/", "org.freedesktop.DBus.ObjectManager").GetManagedObjects(timeout=5)

    def invoke(path, interface, method, timeout=25):
        result = []
        loop = GLib.MainLoop()
        def ok(*args):
            result.append(None)
            loop.quit()
        def failed(error):
            result.append(error)
            loop.quit()
        getattr(iface(path, interface), method)(reply_handler=ok, error_handler=failed, timeout=timeout)
        loop.run()
        if result[0] is not None:
            raise result[0]

    initial = objects()
    adapters = [str(path) for path, data in initial.items() if ADAPTER in data and data[ADAPTER].get("Powered")]
    if not adapters:
        raise RuntimeError("No hay un adaptador Bluetooth activo.")
    adapter = adapters[0]
    devices = {str(p): d[DEVICE] for p, d in initial.items() if DEVICE in d}
    old = next((p for p, d in devices.items() if str(d.get("Address", "")).upper() == old_address.upper()), None)
    if old is None:
        old = next((p for p, d in devices.items() if d.get("Connected") and
                    "xbox" in str(d.get("Name", "")).lower() and str(d.get("Adapter")) == adapter), None)
    seen = set()

    def changed(interface, values, invalidated, path=None):
        if interface == DEVICE and ("RSSI" in values or "AdvertisingData" in values):
            seen.add(str(path))

    def added(path, interfaces):
        if DEVICE in interfaces:
            seen.add(str(path))

    bus.add_signal_receiver(changed, signal_name="PropertiesChanged", dbus_interface=PROPS,
                            path_keyword="path")
    bus.add_signal_receiver(added, signal_name="InterfacesAdded",
                            dbus_interface="org.freedesktop.DBus.ObjectManager")
    agent = Agent(bus)
    manager = iface("/org/bluez", "org.bluez.AgentManager1")
    registered = scanning = disconnected = False
    target = None
    try:
        manager.RegisterAgent(AGENT_PATH, "NoInputNoOutput", timeout=5)
        registered = True
        report("progress", message="Pon el otro mando Xbox en modo de sincronización. Buscando…")
        invoke(adapter, ADAPTER, "StartDiscovery")
        scanning = True
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and target is None:
            pump(0.5)
            for path, data in objects().items():
                path = str(path)
                d = data.get(DEVICE, {})
                if (path in seen and path != old and str(d.get("Adapter")) == adapter
                        and "xbox" in str(d.get("Name", "")).lower() and not d.get("Connected")):
                    target = path
                    break
        invoke(adapter, ADAPTER, "StopDiscovery")
        scanning = False
        if target is None:
            raise RuntimeError("No se encontró otro mando Xbox en modo de sincronización.")
        agent.target = target
        report("progress", message="Mando encontrado. Cambiando la conexión…")
        if old:
            props = iface(old, PROPS).GetAll(DEVICE, timeout=5)
            if props.get("Connected"):
                invoke(old, DEVICE, "Disconnect")
                disconnected = True
        props = iface(target, PROPS).GetAll(DEVICE, timeout=5)
        if not props.get("Paired"):
            invoke(target, DEVICE, "Pair", 40)
        iface(target, PROPS).Set(DEVICE, "Trusted", dbus.Boolean(True), timeout=5)
        props = iface(target, PROPS).GetAll(DEVICE, timeout=5)
        if not props.get("Connected"):
            invoke(target, DEVICE, "Connect", 25)
        address = str(props["Address"])
        deadline = time.monotonic() + 18
        stable = None
        while time.monotonic() < deadline:
            props = iface(target, PROPS).GetAll(DEVICE, timeout=5)
            if props.get("Connected") and props.get("ServicesResolved") and has_input(address):
                stable = stable or time.monotonic()
                if time.monotonic() - stable >= 1.5:
                    report("success", address=address)
                    return
            else:
                stable = None
            pump(0.5)
        raise RuntimeError("El nuevo mando no habilitó su entrada HID.")
    except Exception as exc:
        restored = False
        if disconnected and old:
            report("progress", message="El cambio falló. Recuperando el mando anterior…")
            if target:
                try:
                    invoke(target, DEVICE, "Disconnect", 8)
                except Exception:
                    pass
            try:
                invoke(old, DEVICE, "Connect", 20)
                address = str(iface(old, PROPS).Get(DEVICE, "Address", timeout=5))
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    if has_input(address):
                        restored = True
                        break
                    pump(0.5)
            except Exception:
                pass
        report("failure", message=str(exc), restored=restored, disconnected=disconnected)
    finally:
        if scanning:
            try:
                invoke(adapter, ADAPTER, "StopDiscovery", 5)
            except Exception:
                pass
        if registered:
            try:
                manager.UnregisterAgent(AGENT_PATH, timeout=3)
            except Exception:
                pass


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "")
    except Exception as exc:
        report("failure", message=str(exc), restored=False, disconnected=False)
