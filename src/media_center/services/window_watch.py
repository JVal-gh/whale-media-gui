import re
import subprocess


def _properties(*args):
    try:
        return subprocess.run(
            ["xprop", *args], capture_output=True, text=True, timeout=0.4,
            check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


class WindowWatch:
    """Track the external X11 window opened from a tile."""

    def __init__(self):
        self.window = None

    def closed(self, own_id):
        props = _properties("-root", "_NET_ACTIVE_WINDOW", "_NET_CLIENT_LIST")
        if "_NET_CLIENT_LIST(WINDOW)" not in props:
            return False
        clients = props.split("_NET_CLIENT_LIST(WINDOW)", 1)[1].splitlines()[0]
        ids = {int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]+", clients)}
        if self.window is not None:
            return self.window not in ids
        active = re.search(r"_NET_ACTIVE_WINDOW\(WINDOW\).*?(0x[0-9a-fA-F]+)", props)
        if active:
            wid = int(active.group(1), 16)
            if wid in ids and wid != own_id:
                kind = _properties("-id", hex(wid), "_NET_WM_WINDOW_TYPE")
                if "_NET_WM_WINDOW_TYPE_NORMAL" in kind or "not found" in kind:
                    self.window = wid
        return False
