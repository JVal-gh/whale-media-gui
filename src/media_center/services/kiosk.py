"""Request a normal X11 window close for the Firefox process we launched."""
import ctypes
import re
import subprocess


def close_process_windows(pid: int) -> bool:
    try:
        listing = subprocess.run(
            ["xprop", "-root", "_NET_CLIENT_LIST"], capture_output=True,
            text=True, timeout=1, check=False,
        ).stdout
        windows = re.findall(r"0x[0-9a-fA-F]+", listing)
        targets = []
        for window in windows:
            props = subprocess.run(
                ["xprop", "-id", window, "_NET_WM_PID", "WM_PROTOCOLS"],
                capture_output=True, text=True, timeout=1, check=False,
            ).stdout
            owner = re.search(r"_NET_WM_PID\(CARDINAL\)\s*=\s*(\d+)", props)
            if owner and int(owner.group(1)) == pid and "WM_DELETE_WINDOW" in props:
                targets.append(int(window, 16))
        if not targets:
            return False
        x = ctypes.CDLL("libX11.so.6")
        ptr = ctypes.c_void_p
        ulong = ctypes.c_ulong
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XOpenDisplay.restype = ptr
        x.XInternAtom.argtypes = [ptr, ctypes.c_char_p, ctypes.c_int]
        x.XInternAtom.restype = ulong
        x.XSendEvent.argtypes = [ptr, ulong, ctypes.c_int, ctypes.c_long, ptr]
        x.XFlush.argtypes = [ptr]
        x.XCloseDisplay.argtypes = [ptr]

        class Data(ctypes.Union):
            _fields_ = [("b", ctypes.c_char * 20), ("s", ctypes.c_short * 10),
                        ("l", ctypes.c_long * 5)]

        class ClientMessage(ctypes.Structure):
            _fields_ = [("type", ctypes.c_int), ("serial", ulong),
                        ("send_event", ctypes.c_int), ("display", ptr),
                        ("window", ulong), ("message_type", ulong),
                        ("format", ctypes.c_int), ("data", Data)]

        class Event(ctypes.Union):
            _fields_ = [("client", ClientMessage), ("pad", ctypes.c_long * 24)]

        display = x.XOpenDisplay(None)
        if not display:
            return False
        try:
            protocols = x.XInternAtom(display, b"WM_PROTOCOLS", 0)
            delete = x.XInternAtom(display, b"WM_DELETE_WINDOW", 0)
            for window in targets:
                event = Event()
                event.client.type = 33  # ClientMessage
                event.client.display = display
                event.client.window = window
                event.client.message_type = protocols
                event.client.format = 32
                event.client.data.l[0] = delete
                x.XSendEvent(display, window, 0, 0, ctypes.byref(event))
            x.XFlush(display)
        finally:
            x.XCloseDisplay(display)
        return True
    except (OSError, subprocess.SubprocessError):
        return False
