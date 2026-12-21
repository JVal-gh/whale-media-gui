"""Launch one isolated X server and XFCE session for the supervisor."""

import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile


class XfceSession:
    def __init__(self, *, nested: bool):
        self.nested = nested
        server = "Xephyr" if nested else "Xorg"
        self.executables = {}
        for name in ("xinit", "xauth", "dbus-run-session", "xfce4-session", server):
            executable = shutil.which(name)
            if not executable:
                raise ValueError(f"XFCE on demand requires {name} in PATH")
            self.executables[name] = executable
        vt = os.environ.get("XDG_VTNR", "")
        self.server = self.executables[server]
        if nested:
            self.server_args = ["-screen", "1280x720"]
        else:
            if os.environ.get("DISPLAY") or not vt.isascii() or not vt.isdecimal() or not 1 <= int(vt) <= 63:
                raise ValueError("XFCE on demand requires an EGLFS launch from a local VT with XDG_VTNR")
            self.server_args = [f"vt{vt}", "-keeptty", "-novtswitch"]

    def run(self, supervise) -> int:
        display = next(
            (f":{n}" for n in range(10, 64)
             if not Path(f"/tmp/.X{n}-lock").exists()
             and not Path(f"/tmp/.X11-unix/X{n}").exists()),
            None,
        )
        if display is None:
            raise RuntimeError("No unused X display for XFCE")
        executables = self.executables
        with tempfile.TemporaryDirectory(prefix="whale-xfce-") as directory:
            session_dir = Path(directory)
            server_auth = session_dir / "server.auth"
            client_auth = session_dir / "client.auth"
            server_auth.touch(mode=0o600)
            subprocess.run(
                [executables["xauth"], "-q", "-f", str(server_auth)],
                input=f"add {display} MIT-MAGIC-COOKIE-1 {secrets.token_hex(16)}\n",
                text=True, check=True, timeout=5,
            )
            parent_auth = Path(os.environ.get("XAUTHORITY") or (Path.home() / ".Xauthority"))
            if self.nested and parent_auth.is_file():
                shutil.copyfile(parent_auth, client_auth)
                client_auth.chmod(0o600)
                subprocess.run(
                    [executables["xauth"], "-q", "-f", str(client_auth), "merge", str(server_auth)],
                    check=True, timeout=5,
                )
            else:
                shutil.copyfile(server_auth, client_auth)
                client_auth.chmod(0o600)

            env = os.environ | {"XAUTHORITY": str(client_auth), "XDG_SESSION_TYPE": "x11"}
            for name in ("SESSION_MANAGER", "WAYLAND_DISPLAY", "WAYLAND_SOCKET",
                         "QT_QPA_PLATFORM", "QT_QPA_EGLFS_INTEGRATION"):
                env.pop(name, None)
            if self.nested:
                defaults = session_dir / "defaults"
                defaults.mkdir()
                for base in env.get("XDG_CONFIG_DIRS", "/etc/xdg").split(":"):
                    xfce_defaults = Path(base) / "xfce4"
                    if xfce_defaults.is_absolute() and xfce_defaults.is_dir():
                        (defaults / "xfce4").symlink_to(xfce_defaults, target_is_directory=True)
                        break
                runtime = session_dir / "run"
                runtime.mkdir(mode=0o700)
                env.update(XDG_CACHE_HOME=str(session_dir / "cache"), XDG_CONFIG_HOME=str(session_dir / "config"),
                           XDG_CONFIG_DIRS=str(defaults), XDG_RUNTIME_DIR=str(runtime))
            status_path = session_dir / "status"
            command = [
                executables["xinit"], sys.executable, "-m", "media_center.xfce_session",
                str(status_path), executables["dbus-run-session"], executables["xfce4-session"],
                "--", self.server, display, "-nolisten", "tcp", "-auth", str(server_auth),
                *self.server_args,
            ]
            result = supervise(command, f"XFCE on {display}", env=env)
            if result:
                return result
            if not status_path.is_file():
                return 1
            return int(status_path.read_text(encoding="ascii"))


if __name__ == "__main__":
    # xinit reports the server's status. Record the XFCE client's status separately.
    status_path, dbus_session, xfce_session = sys.argv[1:]
    result = subprocess.run([dbus_session, "--", xfce_session]).returncode
    status = 128 - result if result < 0 else result
    Path(status_path).write_text(str(status), encoding="ascii")
    raise SystemExit(status)
