from __future__ import annotations

import errno
import glob
import json
import os
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QTimer, Signal

from ..handoff import controller_policy


SYS_INPUT = Path("/sys/class/input")


def possible_xbox(path: str) -> bool:
    device = SYS_INPUT / Path(path).name / "device"
    try:
        # Keep the same name/vendor rules as the evdev verification. If sysfs
        # is unavailable or the node is changing, allow evdev to verify it.
        vendor = int((device / "id/vendor").read_text().strip(), 16)
        if vendor == 0x045E:
            return True
        name = (device / "name").read_text().strip()
        return not name or "xbox" in name.lower()
    except (OSError, ValueError):
        return True


class Controller(QObject):
    move = Signal(int, int)
    activate = Signal()
    back = Signal()
    reorder = Signal()
    unavailable = Signal(str)
    connected = Signal(str)
    shortcut_requested = Signal()
    desktop_activity = Signal()
    desktop_clicked = Signal(int, int)
    activity = Signal()
    keyboard_delete = Signal()
    keyboard_accept = Signal()

    def __init__(self, parent: QObject | None = None, *, capture_allowed: bool | None = None):
        super().__init__(parent)
        self.evdev = None
        self.ecodes = None
        self.device = None
        self.grabbed = False
        self.capture_enabled = False
        self.blocked_keys = set()
        self.blocked_axes = set()
        self.desktop = None
        self.shortcut_open = False
        self.keyboard_active = False
        self.right_y = 0.0
        self._scroll_axis = None
        self.pressed = set()
        self.dpad_buttons = {}
        self.dpad_pressed = set()
        self.scan_frames = 0
        self.last_device_path = None
        self.repeat_frames = 0
        self.fast_repeat = lambda: False
        self.resyncing = False
        self.direction = (0, 0)
        self.axes = {"x": 0.0, "y": 0.0, "hat_x": 0, "hat_y": 0}
        self.capture_allowed = (controller_policy(os.environ) == "enabled"
                                if capture_allowed is None else capture_allowed)
        self.missing_module = False
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.poll)
        if not self.capture_allowed:
            return

        try:
            import evdev
            from evdev import ecodes
            self.evdev, self.ecodes = evdev, ecodes
            self.dpad_buttons = {
                ecodes.BTN_DPAD_LEFT: (-1, 0), ecodes.BTN_DPAD_RIGHT: (1, 0),
                ecodes.BTN_DPAD_UP: (0, -1), ecodes.BTN_DPAD_DOWN: (0, 1),
            }
        except ImportError:
            self.missing_module = True
            self.unavailable.emit("Falta python3-evdev; no se puede capturar el mando en exclusiva.")
        self.timer.start()

    def _find_xbox(self) -> None:
        if not self.capture_allowed or self.evdev is None:
            return
        ec = self.ecodes
        # Debian's python3-evdev may expose list_devices() without the
        # writable parameter. Scan event nodes directly so read-only nodes
        # are still considered; InputDevice handles the actual access check.
        paths = [path for path in glob.glob("/dev/input/event*") if possible_xbox(path)]
        preferred = set()
        preferred_address = str(QSettings("MediaCenter", "MediaCenterUI").value(
            "controller/address", "")).lower()
        try:
            status = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "whale-controller/status.json"
            monitored = json.loads(status.read_text()).get("controllers", [])
            preferred = {entry.get("device") for entry in monitored}
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        # Cache only priority. Recheck the node, its address and capabilities
        # on every attempt since Bluetooth/USB can reuse an event number.
        paths.sort(key=lambda path: (path not in preferred, path != self.last_device_path, path))
        for path in paths:
            candidate = None
            try:
                candidate = self.evdev.InputDevice(path)
                if preferred_address and (candidate.uniq or "").lower() != preferred_address:
                    candidate.close()
                    continue
                caps = candidate.capabilities(absinfo=False)
                keys = caps.get(ec.EV_KEY, [])
                axes = caps.get(ec.EV_ABS, [])
                xbox_named = "xbox" in candidate.name.lower()
                microsoft = candidate.info.vendor == 0x045E
                has_gamepad_buttons = ec.BTN_SOUTH in keys and ec.BTN_EAST in keys
                has_stick = ec.ABS_X in axes and ec.ABS_Y in axes
                if (xbox_named or microsoft) and has_gamepad_buttons and has_stick:
                    candidate.grab()
                    self._arm_input(candidate, axes)
                    self.last_device_path = path
                    self.device = candidate
                    self.grabbed = True
                    self.connected.emit(candidate.name)
                    return
                candidate.close()
            except OSError as exc:
                if candidate is not None:
                    candidate.close()
                if exc.errno not in (errno.EACCES, errno.EPERM, errno.ENODEV, errno.ENOENT):
                    self.unavailable.emit(self._error_message(exc))
                    return
        self.unavailable.emit("Mando Xbox no detectado; comprueba Bluetooth y permisos de /dev/input.")

    def _axis_value(self, device, code: int) -> float:
        info = device.absinfo(code)
        center = (info.min + info.max) / 2
        half_range = max((info.max - info.min) / 2, 1)
        return max(-1.0, min(1.0, (info.value - center) / half_range))

    @staticmethod
    def _error_message(exc: OSError) -> str:
        if exc.errno in (errno.EACCES, errno.EPERM):
            return "Sin permiso para capturar el mando. Ejecuta la aplicación dentro de la sesión XFCE de user."
        if exc.errno == errno.EBUSY:
            return "Otro programa ya tiene capturado el mando en exclusiva."
        return f"No se pudo capturar el mando Xbox: {exc}"

    def acquire(self) -> bool:
        if not self.capture_allowed or self.resyncing or self.missing_module:
            return False
        self.capture_enabled = True
        if self.device is None:
            self._find_xbox()
        return self.grabbed

    def _arm_input(self, device, axes) -> None:
        # Discard queued events and ignore controls held through the handoff.
        try:
            while True:
                list(device.read())
        except BlockingIOError:
            pass
        self.blocked_keys = set(device.active_keys())
        self.blocked_axes.clear()
        ec = self.ecodes
        if ec.ABS_RY in axes:
            self._scroll_axis = ec.ABS_RY
        elif hasattr(ec, "ABS_RZ") and ec.ABS_RZ in axes:
            self._scroll_axis = ec.ABS_RZ
        else:
            self._scroll_axis = None
        scroll_codes = (ec.ABS_X, ec.ABS_Y) + ((self._scroll_axis,) if self._scroll_axis is not None else ())
        for code in scroll_codes:
            if code in axes and abs(self._axis_value(device, code)) > .35:
                self.blocked_axes.add(code)
        for code in (ec.ABS_HAT0X, ec.ABS_HAT0Y):
            if code in axes and device.absinfo(code).value:
                self.blocked_axes.add(code)

    def release(self) -> None:
        self.capture_enabled = False
        device, self.device = self.device, None
        self.grabbed = False
        # Closing the descriptor releases the kernel grab even during unplug.
        if device is not None:
            try:
                device.close()
            except OSError:
                pass
        if self.desktop is not None:
            self.desktop.release_buttons()
        self.pressed.clear()
        self.dpad_pressed.clear()
        self.right_y = 0.0
        self.axes = {"x": 0.0, "y": 0.0, "hat_x": 0, "hat_y": 0}
        self.direction = (0, 0)
        self.repeat_frames = 0

    def enter_desktop(self) -> bool:
        if self.desktop is not None:
            return True
        from .desktop import DesktopInput

        try:
            self.desktop = DesktopInput(self.ecodes)
        except (OSError, RuntimeError) as exc:
            self.unavailable.emit(str(exc))
            return False
        self.pressed.clear()
        if self.capture_allowed and not self.acquire():
            # Keep desktop mode armed while the controller is switched off.
            self.scan_frames = 59
        return True

    def leave_desktop(self) -> None:
        self.shortcut_open = False
        if self.desktop is not None:
            self.desktop.close()
            self.desktop = None
        self.pressed.clear()
        self.release()

    def suspend_for_resync(self) -> None:
        self.resyncing = True
        self.release()

    def resume_after_resync(self) -> None:
        self.resyncing = False
        self.scan_frames = 59
        if self.capture_allowed:
            self.timer.start()

    def poll(self) -> None:
        if not self.capture_allowed or self.missing_module or self.resyncing or not self.capture_enabled:
            return
        if self.device is None:
            self.scan_frames += 1
            if self.scan_frames >= 60:
                self.scan_frames = 0
                self._find_xbox()
            return
        device = self.device
        try:
            for event in device.read():
                if self.device is not device:
                    return
                if event.type == self.ecodes.EV_KEY and event.code in self.blocked_keys:
                    if event.value == 0:
                        self.blocked_keys.discard(event.code)
                    continue
                if event.type == self.ecodes.EV_ABS and event.code in self.blocked_axes:
                    if event.code in (self.ecodes.ABS_HAT0X, self.ecodes.ABS_HAT0Y):
                        neutral = event.value == 0
                    else:
                        neutral = abs(self._axis_value(self.device, event.code)) <= .35
                    if neutral:
                        self.blocked_axes.discard(event.code)
                    continue
                if event.type == self.ecodes.EV_KEY and event.code in self.dpad_buttons:
                    if event.value == 1:
                        self.dpad_pressed.add(event.code)
                    elif event.value == 0:
                        self.dpad_pressed.discard(event.code)
                    continue
                if (self.keyboard_active and event.type == self.ecodes.EV_KEY
                        and event.code in (self.ecodes.BTN_SELECT, self.ecodes.BTN_START)):
                    if event.value == 1:
                        if event.code == self.ecodes.BTN_SELECT:
                            self.keyboard_delete.emit()
                        else:
                            self.keyboard_accept.emit()
                    continue
                if self.desktop is not None and event.type == self.ecodes.EV_KEY:
                    if event.value == 1:
                        self.pressed.add(event.code)
                    elif event.value == 0:
                        self.pressed.discard(event.code)
                    return_entry = next((e for e in self.desktop.mapping if e["action"] == "return"), {})
                    chord = {getattr(self.ecodes, name) for name in return_entry.get("codes", [])}
                    if chord and chord <= self.pressed:
                        if event.value == 1:
                            self.shortcut_requested.emit()
                        return
                    if self.shortcut_open:
                        if event.value == 1:
                            if event.code == self.ecodes.BTN_SOUTH:
                                self.activate.emit()
                            elif event.code == self.ecodes.BTN_EAST:
                                self.back.emit()
                        continue
                    point = self.desktop.button(event.code, event.value)
                    if point is not None:
                        self.desktop_clicked.emit(point.x(), point.y())
                    if event.value == 1:
                        self.desktop_activity.emit()
                    continue
                if event.type == self.ecodes.EV_KEY and event.value == 1:
                    if not self.grabbed:
                        continue
                    self.activity.emit()
                    if event.code == self.ecodes.BTN_SOUTH:
                        self.activate.emit()
                    elif event.code == self.ecodes.BTN_EAST:
                        self.back.emit()
                    elif event.code == self.ecodes.BTN_NORTH:
                        self.reorder.emit()
                elif event.type == self.ecodes.EV_ABS:
                    if event.code == self.ecodes.ABS_X:
                        self.axes["x"] = self._axis_value(self.device, self.ecodes.ABS_X)
                    elif event.code == self.ecodes.ABS_Y:
                        self.axes["y"] = self._axis_value(self.device, self.ecodes.ABS_Y)
                    elif event.code == self.ecodes.ABS_HAT0X:
                        self.axes["hat_x"] = event.value
                    elif event.code == self.ecodes.ABS_HAT0Y:
                        self.axes["hat_y"] = event.value
                    elif (
                        (self._scroll_axis is not None and event.code == self._scroll_axis)
                        or (self._scroll_axis is None and event.code in (self.ecodes.ABS_RY, getattr(self.ecodes, "ABS_RZ", -1)))
                    ):
                        self.right_y = self._axis_value(self.device, event.code)
        except BlockingIOError:
            pass
        except OSError as exc:
            if self.device is not device:
                return
            self.release()
            self.capture_enabled = True
            self.scan_frames = 59
            self.unavailable.emit(f"Se perdió la conexión con el mando: {exc}")
            return

        if self.device is not device:
            return
        x, y = self.axes["x"], self.axes["y"]
        hx, hy = self.axes["hat_x"], self.axes["hat_y"]
        if self.ecodes.ABS_X in self.blocked_axes:
            x = 0.0
        if self.ecodes.ABS_Y in self.blocked_axes:
            y = 0.0
        if self.ecodes.ABS_HAT0X in self.blocked_axes:
            hx = 0
        if self.ecodes.ABS_HAT0Y in self.blocked_axes:
            hy = 0
        hx = hx or sum(self.dpad_buttons[code][0] for code in self.dpad_pressed)
        hy = hy or sum(self.dpad_buttons[code][1] for code in self.dpad_pressed)
        if self.desktop is not None and not self.shortcut_open:
            self.desktop.tick(x, y, hx, hy, self.right_y)
            return
        direction = (hx if hx else (1 if x > .55 else -1 if x < -.55 else 0),
                     hy if hy else (1 if y > .55 else -1 if y < -.55 else 0))
        if direction != self.direction:
            self.direction = direction
            self.repeat_frames = 0
            if direction != (0, 0):
                self.activity.emit()
                self.move.emit(*direction)
        elif direction != (0, 0):
            self.repeat_frames += 1
            if self.fast_repeat():
                interval = 2 if self.repeat_frames > 75 else 3
                if self.repeat_frames > 15 and (self.repeat_frames - 15) % interval == 0:
                    self.move.emit(*direction)
            elif self.repeat_frames > 20 and self.repeat_frames % 7 == 0:
                self.move.emit(*direction)

    def close(self) -> None:
        self.timer.stop()
        self.leave_desktop()
