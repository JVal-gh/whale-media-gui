"""Toolkit-agnostic Xbox controller bridge for Wayland sessions using evdev + uinput."""

from __future__ import annotations

import errno
import glob
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Callable


SYS_INPUT = Path("/sys/class/input")


def possible_xbox_sysfs(path: str, sys_input: Path = SYS_INPUT) -> bool:
    """Filter event nodes by Xbox name/vendor using sysfs before opening with evdev."""
    device = sys_input / Path(path).name / "device"
    try:
        vendor = int((device / "id/vendor").read_text(encoding="utf-8").strip(), 16)
        if vendor == 0x045E:
            return True
        name = (device / "name").read_text(encoding="utf-8").strip()
        return not name or "xbox" in name.lower()
    except (OSError, ValueError):
        return True


class UInputPointer:
    """Virtual mouse/wheel device exposed to Wayland compositors via /dev/uinput."""

    def __init__(self, evdev_mod: Any = None) -> None:
        self.evdev = evdev_mod
        self.ecodes = None
        self.uinput = None
        self.available = False
        self.held_buttons: set[str] = set()
        if self.evdev is None:
            try:
                import evdev  # type: ignore[import-not-found]
                self.evdev = evdev
            except ImportError:
                print("wayland-controller: python3-evdev no disponible; puntero virtual desactivado.",
                      file=sys.stderr, flush=True)
                return
        self.ecodes = self.evdev.ecodes
        ec = self.ecodes
        capabilities = {
            ec.EV_REL: [ec.REL_X, ec.REL_Y, ec.REL_WHEEL],
            ec.EV_KEY: [ec.BTN_LEFT, ec.BTN_RIGHT, ec.BTN_MIDDLE],
        }
        try:
            self.uinput = self.evdev.UInput(capabilities, name="whale-wayland-pointer")
            self.available = True
        except Exception as exc:
            uinput_error = getattr(getattr(self.evdev, "uinput", None), "UInputError", ())
            if not isinstance(exc, OSError) and not (uinput_error and isinstance(exc, uinput_error)):
                raise
            print(f"wayland-controller: no se pudo abrir /dev/uinput ({exc}); "
                  "solo funcionará la navegación por D-pad/menú/teclado.",
                  file=sys.stderr, flush=True)

    def move(self, dx: int, dy: int) -> None:
        if not self.available or self.uinput is None or (dx == 0 and dy == 0):
            return
        ec = self.ecodes
        if dx:
            self.uinput.write(ec.EV_REL, ec.REL_X, int(dx))
        if dy:
            self.uinput.write(ec.EV_REL, ec.REL_Y, int(dy))
        self.uinput.syn()

    def scroll(self, delta: int) -> None:
        if not self.available or self.uinput is None or delta == 0:
            return
        ec = self.ecodes
        self.uinput.write(ec.EV_REL, ec.REL_WHEEL, int(delta))
        self.uinput.syn()

    def button(self, name: str, pressed: bool) -> None:
        if not self.available or self.uinput is None:
            return
        ec = self.ecodes
        code = ec.BTN_LEFT if name == "left" else ec.BTN_RIGHT
        if pressed:
            self.held_buttons.add(name)
        else:
            self.held_buttons.discard(name)
        self.uinput.write(ec.EV_KEY, code, 1 if pressed else 0)
        self.uinput.syn()

    def release_buttons(self) -> None:
        for name in list(self.held_buttons):
            self.button(name, False)

    def close(self) -> None:
        self.release_buttons()
        uinput, self.uinput = self.uinput, None
        self.available = False
        if uinput is not None:
            try:
                uinput.close()
            except OSError:
                pass


class WaylandControllerBridge:
    """Route Xbox controller input between uinput pointer and Wayland overlays."""

    def __init__(
        self,
        *,
        capture_allowed: bool,
        is_menu_open: Callable[[], bool],
        is_keyboard_open: Callable[[], bool],
        on_shortcut: Callable[[], None],
        on_move: Callable[[int, int], None],
        on_activate: Callable[[], None],
        on_back: Callable[[], None],
        on_toggle_keyboard: Callable[[], None],
        on_key: Callable[[str], None],
        on_connection_changed: Callable[[bool], None] | None = None,
        pointer: Any = None,
        evdev_mod: Any = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.capture_allowed = bool(capture_allowed)
        self.is_menu_open = is_menu_open
        self.is_keyboard_open = is_keyboard_open
        self.on_shortcut = on_shortcut
        self.on_move = on_move
        self.on_activate = on_activate
        self.on_back = on_back
        self.on_toggle_keyboard = on_toggle_keyboard
        self.on_key = on_key
        self.on_connection_changed = on_connection_changed
        self.pointer = pointer
        self._owns_pointer = False
        self.clock = clock

        self.evdev = evdev_mod
        self.ecodes = None
        if self.evdev is None and self.capture_allowed:
            try:
                import evdev  # type: ignore[import-not-found]
                self.evdev = evdev
            except ImportError:
                self.evdev = None
        if self.evdev is not None:
            self.ecodes = self.evdev.ecodes

        self.device = None
        self.grabbed = False
        self.last_device_path: str | None = None
        self.scan_frames = 59
        self.blocked_keys: set[int] = set()
        self.blocked_axes: set[int] = set()
        self.pressed: set[int] = set()
        self.dpad_pressed: set[int] = set()
        self.axes = {"x": 0.0, "y": 0.0, "hat_x": 0, "hat_y": 0}
        self.right_y = 0.0
        self._scroll_axis: int | None = None
        self.remainder = [0.0, 0.0]
        self.last_scroll = 0.0
        self.dpad_direction: tuple[int, int] = (0, 0)
        self.dpad_next = 0.0

        self.dpad_buttons: dict[int, tuple[int, int]] = {}
        if self.ecodes is not None:
            ec = self.ecodes
            self.dpad_buttons = {
                ec.BTN_DPAD_LEFT: (-1, 0),
                ec.BTN_DPAD_RIGHT: (1, 0),
                ec.BTN_DPAD_UP: (0, -1),
                ec.BTN_DPAD_DOWN: (0, 1),
            }

    def _ensure_pointer(self) -> Any:
        if self.pointer is None:
            self.pointer = UInputPointer(self.evdev)
            self._owns_pointer = True
        return self.pointer

    def _axis_value(self, device: Any, code: int, raw: int) -> float:
        try:
            info = device.absinfo(code)
            span = info.max - info.min
            if span <= 0:
                return 0.0
            center = (info.max + info.min) / 2.0
            return max(-1.0, min(1.0, (raw - center) / (span / 2.0)))
        except (AttributeError, OSError):
            return 0.0

    def _find_xbox(self) -> None:
        if not self.capture_allowed or self.evdev is None or self.ecodes is None:
            return
        ec = self.ecodes
        paths = [path for path in glob.glob("/dev/input/event*") if possible_xbox_sysfs(path)]
        preferred: set[str] = set()
        try:
            status = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "whale-controller/status.json"
            monitored = json.loads(status.read_text(encoding="utf-8")).get("controllers", [])
            preferred = {entry.get("device") for entry in monitored if isinstance(entry, dict)}
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        paths.sort(key=lambda path: (path not in preferred, path != self.last_device_path, path))
        for path in paths:
            candidate = None
            try:
                candidate = self.evdev.InputDevice(path)
                caps = candidate.capabilities(absinfo=False)
                keys = caps.get(ec.EV_KEY, [])
                axes = caps.get(ec.EV_ABS, [])
                if ec.BTN_SOUTH not in keys or not (ec.ABS_X in axes and ec.ABS_Y in axes):
                    candidate.close()
                    continue
                os.set_blocking(candidate.fd, False)
                candidate.grab()
                self.device = candidate
                self.grabbed = True
                self.last_device_path = path
                self.blocked_keys = set(candidate.active_keys())
                self.blocked_axes = set()
                if ec.ABS_RY in axes:
                    self._scroll_axis = ec.ABS_RY
                elif hasattr(ec, "ABS_RZ") and ec.ABS_RZ in axes:
                    self._scroll_axis = ec.ABS_RZ
                else:
                    self._scroll_axis = None
                check_axes = [ec.ABS_X, ec.ABS_Y, ec.ABS_HAT0X, ec.ABS_HAT0Y]
                if self._scroll_axis is not None:
                    check_axes.append(self._scroll_axis)
                for axis_code in check_axes:
                    if axis_code in axes:
                        try:
                            info = candidate.absinfo(axis_code)
                            if axis_code in (ec.ABS_HAT0X, ec.ABS_HAT0Y):
                                if info.value != 0:
                                    self.blocked_axes.add(axis_code)
                            elif abs(self._axis_value(candidate, axis_code, info.value)) > 0.35:
                                self.blocked_axes.add(axis_code)
                        except OSError:
                            pass
                self._ensure_pointer()
                if self.on_connection_changed is not None:
                    self.on_connection_changed(True)
                return
            except OSError as exc:
                if candidate is not None:
                    try:
                        candidate.close()
                    except OSError:
                        pass
                if exc.errno not in (errno.EACCES, errno.EBUSY, errno.ENODEV, errno.ENOENT):
                    continue

    def _release_device(self, *, notify: bool = True) -> None:
        was_connected = self.device is not None
        device, self.device = self.device, None
        self.grabbed = False
        if device is not None:
            try:
                device.ungrab()
            except OSError:
                pass
            try:
                device.close()
            except OSError:
                pass
        if self.pointer is not None:
            self.pointer.release_buttons()
        self.pressed.clear()
        self.dpad_pressed.clear()
        self.blocked_keys.clear()
        self.blocked_axes.clear()
        self.axes = {"x": 0.0, "y": 0.0, "hat_x": 0, "hat_y": 0}
        self.right_y = 0.0
        self._scroll_axis = None
        self.remainder = [0.0, 0.0]
        self.dpad_direction = (0, 0)
        if was_connected and notify and self.on_connection_changed is not None:
            self.on_connection_changed(False)

    def handle_event(self, event: Any) -> None:
        """Process a single evdev InputEvent."""
        if self.ecodes is None:
            return
        ec = self.ecodes
        etype, code, value = event.type, event.code, event.value

        if etype == ec.EV_KEY and code in self.blocked_keys:
            if value == 0:
                self.blocked_keys.discard(code)
            return
        if etype == ec.EV_ABS and code in self.blocked_axes:
            if code in (ec.ABS_HAT0X, ec.ABS_HAT0Y):
                neutral = value == 0
            elif self.device is not None:
                neutral = abs(self._axis_value(self.device, code, value)) <= 0.35
            else:
                neutral = abs(value) <= 0.35
            if neutral:
                self.blocked_axes.discard(code)
            return

        if etype == ec.EV_ABS:
            val = value if self.device is None else self._axis_value(self.device, code, value)
            if code == ec.ABS_X:
                self.axes["x"] = val
            elif code == ec.ABS_Y:
                self.axes["y"] = val
            elif code == ec.ABS_HAT0X:
                self.axes["hat_x"] = int(value)
            elif code == ec.ABS_HAT0Y:
                self.axes["hat_y"] = int(value)
            elif (
                (self._scroll_axis is not None and code == self._scroll_axis)
                or (self._scroll_axis is None and code in (ec.ABS_RY, getattr(ec, "ABS_RZ", -1)))
            ):
                self.right_y = val
            return

        if etype != ec.EV_KEY:
            return

        if code in self.dpad_buttons:
            if value == 1:
                self.dpad_pressed.add(code)
            elif value == 0:
                self.dpad_pressed.discard(code)
            return

        if value == 1:
            self.pressed.add(code)
        elif value == 0:
            self.pressed.discard(code)
        else:
            return  # Ignore autorepeat events from evdev keys.

        keyboard_open = self.is_keyboard_open()
        menu_open = self.is_menu_open()
        chord_held = ec.BTN_SELECT in self.pressed and ec.BTN_START in self.pressed

        if chord_held and value == 1:
            if self.pointer is not None:
                self.pointer.release_buttons()
            self.on_shortcut()
            return

        if keyboard_open:
            if code == ec.BTN_THUMBL:
                self._ensure_pointer().button("left", value == 1)
                return
            if value != 1:
                return
            if code == ec.BTN_SELECT:
                self.on_key("BackSpace")
            elif code == ec.BTN_START:
                self.on_key("Aceptar")
            elif code == ec.BTN_TL:
                self.on_key("Shift+Tab")
            elif code == ec.BTN_TR:
                self.on_key("Tab")
            elif code == ec.BTN_SOUTH:
                self.on_activate()
            elif code == ec.BTN_EAST:
                self.on_back()
            return

        if menu_open:
            if code == ec.BTN_THUMBL:
                self._ensure_pointer().button("left", value == 1)
                return
            if value != 1:
                return
            if code == ec.BTN_SOUTH:
                self.on_activate()
            elif code == ec.BTN_EAST:
                self.on_back()
            return

        # Web browsing mode (both menu and keyboard closed).
        if code == ec.BTN_SOUTH:
            self._ensure_pointer().button("left", value == 1)
        elif code == ec.BTN_THUMBR:
            self._ensure_pointer().button("right", value == 1)
        elif value == 1:
            if code == ec.BTN_EAST:
                self.on_key("BrowserBack")
            elif code == ec.BTN_NORTH:
                self.on_key("Return")
            elif code == ec.BTN_WEST:
                self.on_toggle_keyboard()
            elif code == ec.BTN_TL:
                self.on_key("Shift+Tab")
            elif code == ec.BTN_TR:
                self.on_key("Tab")

    def _tick_analog(self, now: float) -> None:
        pointer = self.pointer
        if pointer is None:
            return
        # Left stick always drives the virtual pointer, even while overlays are open.
        for i, raw in enumerate((self.axes["x"], self.axes["y"])):
            speed = 0.0 if abs(raw) < 0.18 else (abs(raw) - 0.18) / 0.82 * 12.0 * (1.0 if raw > 0 else -1.0)
            self.remainder[i] += speed
        dx, dy = int(self.remainder[0]), int(self.remainder[1])
        self.remainder[0] -= dx
        self.remainder[1] -= dy
        if dx or dy:
            pointer.move(dx, dy)

        # Right stick Y always drives vertical scroll.
        if abs(self.right_y) > 0.35 and now - self.last_scroll > 0.12:
            pointer.scroll(-1 if self.right_y > 0 else 1)
            self.last_scroll = now

    def _tick_dpad(self, now: float) -> None:
        hx = self.axes["hat_x"] or sum(self.dpad_buttons[code][0] for code in self.dpad_pressed)
        hy = self.axes["hat_y"] or sum(self.dpad_buttons[code][1] for code in self.dpad_pressed)
        direction = (
            1 if hx > 0 else -1 if hx < 0 else 0,
            1 if hy > 0 else -1 if hy < 0 else 0,
        )
        overlay_open = self.is_keyboard_open() or self.is_menu_open()
        initial_delay = 0.35 if overlay_open else 0.45
        repeat_delay = 0.12 if overlay_open else 0.16

        if direction != self.dpad_direction:
            self.dpad_direction = direction
            if direction != (0, 0):
                self._emit_direction(direction, overlay_open)
                self.dpad_next = now + initial_delay
        elif direction != (0, 0) and now >= self.dpad_next:
            self._emit_direction(direction, overlay_open)
            self.dpad_next = now + repeat_delay

    def _emit_direction(self, direction: tuple[int, int], overlay_open: bool) -> None:
        dx, dy = direction
        if overlay_open:
            self.on_move(dx, dy)
            return
        if dx > 0:
            self.on_key("Right")
        elif dx < 0:
            self.on_key("Left")
        elif dy > 0:
            self.on_key("Down")
        elif dy < 0:
            self.on_key("Up")

    def tick(self, now: float | None = None) -> None:
        """Advance analog pointer/scroll and D-pad repeat timers."""
        current = self.clock() if now is None else now
        self._tick_analog(current)
        self._tick_dpad(current)

    def poll(self) -> bool:
        """Poll evdev once and advance timers. Always returns True for GLib.timeout_add."""
        if not self.capture_allowed or self.evdev is None:
            return True
        if self.device is None:
            self.scan_frames += 1
            if self.scan_frames >= 60:
                self.scan_frames = 0
                self._find_xbox()
            return True
        device = self.device
        try:
            for event in device.read():
                if self.device is not device:
                    return True
                self.handle_event(event)
        except BlockingIOError:
            pass
        except OSError:
            if self.device is device:
                self._release_device(notify=True)
                self.scan_frames = 59
            return True
        self.tick()
        return True

    def close(self) -> None:
        self._release_device(notify=False)
        if self._owns_pointer and self.pointer is not None:
            self.pointer.close()
            self.pointer = None
            self._owns_pointer = False
