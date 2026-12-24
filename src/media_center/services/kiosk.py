"""WPE/Cog web kiosk launcher under labwc with Whale's Wayland top bar."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
from typing import Mapping
from urllib.parse import urlparse


WEB_KIOSK_ROOT = Path.home() / ".local" / "share" / "media-center-ui" / "wpe-kiosk"

_WAYLAND_STRIP_ENV_KEYS = (
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "WLR_BACKENDS",
    "DBUS_SESSION_BUS_ADDRESS",
    "QT_QPA_PLATFORM",
    "QT_QPA_EGLFS_INTEGRATION",
    "WHALE_SESSION_ACTIONS",
    "WHALE_CONTROLLER_POLICY",
    "WHALE_SESSION_REQUEST",
    "WHALE_SESSION_FAILED",
    "WHALE_RETURN_TILE_ID",
)

_LABWC_RC_XML = """<?xml version="1.0"?>
<labwc_config>
  <core>
    <decoration>client</decoration>
  </core>
  <theme>
    <cornerRadius>0</cornerRadius>
  </theme>
  <windowRules>
    <windowRule identifier="*">
      <action name="Maximize" />
    </windowRule>
  </windowRules>
  <keyboard>
    <default />
    <keybind key="A-F4">
      <action name="Exit" />
    </keybind>
  </keyboard>
</labwc_config>
"""


def _labwc_rc_xml(scale: float = 1.0, *, overlay_controls: bool = True) -> str:
    size = max(8, round(10 * max(0.75, min(2.0, scale))))
    fonts = "".join(
        f'    <font place="{place}" name="DejaVu Sans" size="{size}" />\n'
        for place in ("ActiveWindow", "InactiveWindow", "MenuItem", "MenuHeader", "OnScreenDisplay")
    )
    xml = _LABWC_RC_XML.replace("  </theme>\n", fonts + "  </theme>\n")
    if overlay_controls:
        menu_bind = (
            '    <keybind key="C-A-m">\n'
            '      <action name="Execute" command="sh -c \'pkill -USR1 -f &quot;media_center\\.ui\\.kiosk_bar&quot; || true\'" />\n'
            '    </keybind>\n'
        )
        xml = xml.replace("  </keyboard>\n", menu_bind + "  </keyboard>\n")
    return xml


def is_valid_http_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def extract_kiosk_url(value: str | list[str] | tuple[str, ...] | None) -> str | None:
    """Return the first valid http(s) URL from a command string or argv sequence."""
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        if is_valid_http_url(stripped):
            return stripped
        try:
            tokens = shlex.split(stripped)
        except ValueError:
            return None
    else:
        tokens = list(value)
    for token in tokens:
        if is_valid_http_url(token):
            return token.strip()
    return None


def is_firefox_web_command(value: str | list[str] | tuple[str, ...] | None) -> bool:
    """Return True if a command invokes Firefox/Firefox ESR with an http(s) URL."""
    if value is None:
        return False
    if isinstance(value, str):
        try:
            argv = shlex.split(value)
        except ValueError:
            return False
    else:
        argv = list(value)
    if not argv:
        return False
    executable = Path(argv[0]).name.lower()
    if executable not in ("firefox", "firefox-esr"):
        return False
    return extract_kiosk_url(argv[1:]) is not None


def wpe_kiosk_profile_dirs(root: Path | None = None, *, create: bool = True) -> tuple[Path, Path, Path, Path, Path]:
    """Return (data_dir, cache_dir, config_dir, cookies_sqlite, labwc_dir) for WPE/Cog."""
    base = (WEB_KIOSK_ROOT if root is None else Path(root)).expanduser()
    data_dir = base / "data"
    cache_dir = base / "cache"
    config_dir = base / "config"
    labwc_dir = base / "labwc"
    cookies_path = data_dir / "cookies.sqlite"
    if create:
        for directory in (data_dir, cache_dir, config_dir, labwc_dir):
            directory.mkdir(parents=True, exist_ok=True)
    return data_dir, cache_dir, config_dir, cookies_path, labwc_dir


def _write_labwc_session(
    labwc_dir: Path,
    *,
    cog_command: list[str],
    labwc_bin: str,
    title: str,
    accent: str,
    scale: float | None = None,
    overlay_controls: bool = True,
    keyboard_close_on_accept: bool = False,
    controller_policy: str = "disabled",
) -> Path:
    rc_path = labwc_dir / "rc.xml"
    rc_path.write_text(_labwc_rc_xml(scale or 1.0, overlay_controls=overlay_controls), encoding="utf-8")

    src_root = str(Path(__file__).resolve().parents[2])
    bar_cmd = [
        "env",
        "GDK_BACKEND=wayland",
        f"WHALE_CONTROLLER_POLICY={controller_policy}",
        f"PYTHONPATH={src_root}",
        sys.executable or "/usr/bin/python3",
        "-m",
        "media_center.ui.kiosk_bar",
        "--title",
        title or "Web",
        "--accent",
        accent or "#88a9ff",
        *(["--scale", f"{scale:g}"] if scale else []),
        *([] if overlay_controls else ["--no-menu"]),
        *(["--close-on-accept"] if keyboard_close_on_accept else []),
        "--exit-cmd",
        f"{labwc_bin} --exit",
    ]
    session_script = labwc_dir / "session.sh"
    script_body = "\n".join([
        "#!/bin/sh",
        'BAR_PID=""',
        'COG_PID=""',
        'cleanup() { kill "$COG_PID" "$BAR_PID" 2>/dev/null || true; }',
        "trap cleanup INT TERM EXIT",
        f"{shlex.join(bar_cmd)} &",
        "BAR_PID=$!",
        f"{shlex.join(cog_command)} &",
        "COG_PID=$!",
        'wait "$COG_PID"',
        "STATUS=$?",
        "cleanup",
        f"{shlex.quote(labwc_bin)} --exit >/dev/null 2>&1 || true",
        'exit "$STATUS"',
        "",
    ])
    session_script.write_text(script_body, encoding="utf-8")
    try:
        session_script.chmod(0o755)
    except OSError:
        pass
    return session_script


def wpe_kiosk_launch(
    url: str,
    *,
    title: str = "Web",
    accent: str = "#88a9ff",
    use_labwc: bool = True,
    nested: bool = False,
    profile_root: Path | None = None,
    base_env: Mapping[str, str] | None = None,
    create_dirs: bool = True,
    scale: float | None = None,
    overlay_controls: bool = True,
    keyboard_close_on_accept: bool = False,
    controller_policy: str | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build the WPE/Cog launch command under labwc (with Whale's Wayland bar and SQLite cookies)."""
    if not is_valid_http_url(url):
        raise ValueError(f"URL de kiosco no válida: {url}")
    data_dir, cache_dir, config_dir, cookies_path, labwc_dir = wpe_kiosk_profile_dirs(
        profile_root, create=create_dirs
    )
    cog_bin = shutil.which("cog") or "cog"
    labwc_bin = shutil.which("labwc") or "labwc"

    cog_command = [
        cog_bin,
        "--platform=wl",
        "--enable-media-capabilities=true",
        "--webprocess-failure=exit",
        f"--cookie-jar=sqlite:{cookies_path}",
        *([f"--scale={scale:g}"] if scale else []),
        url.strip(),
    ]

    env = dict(os.environ if base_env is None else base_env)
    if use_labwc:
        for key in _WAYLAND_STRIP_ENV_KEYS:
            if nested and key in ("DISPLAY", "WAYLAND_DISPLAY"):
                continue
            env.pop(key, None)
        if not nested:
            env.setdefault("LIBSEAT_BACKEND", "logind")

    env["XDG_DATA_HOME"] = str(data_dir)
    env["XDG_CACHE_HOME"] = str(cache_dir)
    env["XDG_CONFIG_HOME"] = str(config_dir)
    env["GTK_USE_PORTAL"] = "0"
    env.setdefault("GST_VAAPI_ALL_DRIVERS", "1")
    env.setdefault("WEBKIT_GST_ENABLE_HLS_SUPPORT", "1")

    if use_labwc:
        if create_dirs:
            bar_policy = "disabled" if nested else ("enabled" if controller_policy == "enabled" else "disabled")
            session_script = _write_labwc_session(
                labwc_dir,
                cog_command=cog_command,
                labwc_bin=labwc_bin,
                title=title,
                accent=accent,
                scale=scale,
                overlay_controls=overlay_controls,
                keyboard_close_on_accept=keyboard_close_on_accept,
                controller_policy=bar_policy,
            )
        else:
            session_script = labwc_dir / "session.sh"
        return [labwc_bin, "-C", str(labwc_dir), "-S", str(session_script)], env
    return cog_command, env


def terminate_kiosk_process(process: subprocess.Popen) -> bool:
    """Request a clean shutdown of a spawned kiosk process group."""
    if process.poll() is not None:
        return True
    try:
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        return True
    except ProcessLookupError:
        return True
    except OSError:
        try:
            process.terminate()
            return True
        except OSError:
            return False


def close_process_windows(pid: int) -> bool:
    """Request a normal X11 window close for a process when running under X11."""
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
