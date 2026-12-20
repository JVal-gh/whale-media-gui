"""Probe the focused X11 application after a gamepad click, outside the UI thread."""
import re
import subprocess
import sys
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio, GLib


def active_window():
    prop = subprocess.check_output(["xprop", "-root", "_NET_ACTIVE_WINDOW"], text=True)
    return re.search(r"0x[0-9a-fA-F]+", prop).group()


def editable_at(node, x, y, depth=0, web=False):
    if not node or depth > 48:
        return False
    states = node.get_state_set()
    state = Atspi.StateType
    if node.get_role() == Atspi.Role.DOCUMENT_WEB:
        web = states.contains(state.FOCUSED)
    if (states.contains(state.FOCUSED) or web) and (
            states.contains(state.EDITABLE) or node.get_role() == Atspi.Role.TERMINAL):
        rect = node.get_extents(Atspi.CoordType.SCREEN)
        return rect.x <= x < rect.x + rect.width and rect.y <= y < rect.y + rect.height
    if states.contains(state.MANAGES_DESCENDANTS):
        hit = node.get_accessible_at_point(x, y, Atspi.CoordType.SCREEN)
        return hit != node and editable_at(hit, x, y, depth + 1, web)
    for i in range(node.get_child_count()):
        child = node.get_child_at_index(i)
        try:
            if editable_at(child, x, y, depth + 1, web):
                return True
        except GLib.Error:
            continue
    return False


def find_app(pid):
    desktop = Atspi.get_desktop(0)
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        try:
            if app and app.get_process_id() == pid:
                return app
        except GLib.Error:
            continue


def wake_firefox():
    # Firefox registers lazily. Request accessibility only during registration.
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    def status(method, args):
        return bus.call_sync("org.a11y.Bus", "/org/a11y/bus",
                             "org.freedesktop.DBus.Properties", method, args,
                             None, Gio.DBusCallFlags.NONE, 250, None)
    key = ("org.a11y.Status", "IsEnabled")
    if status("Get", GLib.Variant("(ss)", key)).unpack()[0]:
        return
    def enable(value):
        status("Set", GLib.Variant("(ssv)", (*key, GLib.Variant("b", value))))
    try:
        enable(True)
    finally:
        enable(False)
    time.sleep(.25)


def check(x, y):
    window = active_window()
    prop = subprocess.check_output(["xprop", "-id", window, "_NET_WM_PID", "WM_CLASS"], text=True)
    pid = int(prop.splitlines()[0].split()[-1])
    app = find_app(pid)
    firefox = "firefox" in prop.lower()
    if not app and firefox:
        wake_firefox()
        while GLib.MainContext.default().iteration(False):
            pass
        app = find_app(pid)
    if not app:
        return False
    if not firefox:
        return editable_at(app, x, y) and active_window() == window
    for i in range(app.get_child_count()):
        frame = app.get_child_at_index(i)
        if not frame or not frame.get_state_set().contains(Atspi.StateType.ACTIVE):
            continue
        # Gecko supports window-relative hit testing even when SCREEN returns None.
        rect = frame.get_extents(Atspi.CoordType.SCREEN)
        hit = frame.get_accessible_at_point(x - rect.x, y - rect.y, Atspi.CoordType.WINDOW)
        if hit and hit.get_state_set().contains(Atspi.StateType.EDITABLE):
            return active_window() == window
        if editable_at(frame, x, y):
            return active_window() == window
    return False


if __name__ == "__main__":
    try:
        if check(int(sys.argv[1]), int(sys.argv[2])):
            print("editable")
    except (GLib.Error, OSError, subprocess.SubprocessError, ValueError, AttributeError):
        pass
