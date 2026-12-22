"""Launch one isolated X server and XFCE session for the supervisor."""

import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
from .handoff import CONTROLLER_POLICY_ENV, X11_FAILSAFE_ENV, controller_policy
from .volume_launch import VOLUME_ARGS, write_shortcut


class XfceSession:
    def __init__(self, *, nested: bool):
        self.nested = nested
        server = "Xephyr" if nested else "Xorg"
        self.executables = {}
        for name in ("xinit", "xauth", "dbus-run-session", "xfce4-session", "xfce4-session-logout", "xfwm4", server):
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

    def run(self, supervise, *, volumes: bool = False, failsafe: list[str] | None = None) -> int:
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

            env = os.environ | {
                "XAUTHORITY": str(client_auth),
                CONTROLLER_POLICY_ENV: "disabled",
                "XDG_SESSION_TYPE": "x11",
                "XDG_CURRENT_DESKTOP": "XFCE",
                "XDG_MENU_PREFIX": "xfce-",
            }
            for name in ("SESSION_MANAGER", "WAYLAND_DISPLAY", "WAYLAND_SOCKET",
                         "QT_QPA_PLATFORM", "QT_QPA_EGLFS_INTEGRATION"):
                env.pop(name, None)
            if not self.nested:
                env.update(GDK_SCALE="2", GDK_DPI_SCALE="1", QT_SCALE_FACTOR="2")
            if self.nested:
                defaults = session_dir / "defaults"
                defaults.mkdir()
                for resource in ("xfce4", "menus"):
                    for base in env.get("XDG_CONFIG_DIRS", "/etc/xdg").split(":"):
                        source = Path(base) / resource
                        if source.is_absolute() and source.is_dir():
                            (defaults / resource).symlink_to(source, target_is_directory=True)
                            break
                runtime = session_dir / "run"
                runtime.mkdir(mode=0o700)
                env.update(XDG_CACHE_HOME=str(session_dir / "cache"), XDG_CONFIG_HOME=str(session_dir / "config"),
                           XDG_CONFIG_DIRS=str(defaults), XDG_RUNTIME_DIR=str(runtime))
            if not volumes and failsafe is None:
                share = session_dir / "share"
                write_shortcut(share / "applications", [sys.executable, *VOLUME_ARGS])
                env["XDG_DATA_DIRS"] = f'{share}:{env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"}'
            status_path = session_dir / "status"
            policy = "disabled" if self.nested else controller_policy(os.environ)
            if failsafe is not None:
                env[X11_FAILSAFE_ENV] = "1"
                client = ["--application", policy, executables["xfwm4"], *failsafe]
                label = "Whale X11 failsafe"
            elif volumes:
                client = ["--application", policy, executables["xfwm4"], sys.executable, *VOLUME_ARGS, "--fullscreen"]
                label = "Volume configurator"
            else:
                client = ["--desktop", policy, executables["xfce4-session"], executables["xfce4-session-logout"],
                          "nested" if self.nested else "native"]
                label = "XFCE"
            command = [
                executables["xinit"], sys.executable, "-m", "media_center.xfce_session",
                str(status_path), executables["dbus-run-session"], *client,
                "--", self.server, display, "-nolisten", "tcp", "-auth", str(server_auth),
                *self.server_args,
            ]
            result = supervise(command, f"{label} on {display}", env=env)
            if result:
                return result
            if not status_path.is_file():
                return 1
            return int(status_path.read_text(encoding="ascii"))


def run_desktop(policy: str, xfce_session: str, logout: str, mode: str) -> int:
    desktop = subprocess.Popen([xfce_session], env=os.environ | {CONTROLLER_POLICY_ENV: "disabled"})
    overlay = None
    try:
        try:
            overlay = subprocess.Popen(
                [sys.executable, "-m", "media_center.xfce_shortcuts", logout, mode],
                env=os.environ | {CONTROLLER_POLICY_ENV: policy},
            )
        except OSError as error:
            print(f"Could not start the XFCE shortcut menu: {error}", file=sys.stderr)
        return desktop.wait()
    finally:
        if overlay is not None and overlay.poll() is None:
            overlay.terminate()
            try:
                overlay.wait(timeout=2)
            except subprocess.TimeoutExpired:
                overlay.kill()
                overlay.wait()


def run_application(policy: str, window_manager: str, *command: str) -> int:
    wm = subprocess.Popen(
        [window_manager, "--compositor=off"], env=os.environ | {CONTROLLER_POLICY_ENV: "disabled"},
    )
    try:
        return subprocess.run(command, env=os.environ | {CONTROLLER_POLICY_ENV: policy}).returncode
    finally:
        if wm.poll() is None:
            wm.terminate()
            try:
                wm.wait(timeout=2)
            except subprocess.TimeoutExpired:
                wm.kill()
                wm.wait()


if __name__ == "__main__":
    if sys.argv[1] == "--desktop":
        result = run_desktop(*sys.argv[2:])
        raise SystemExit(128 - result if result < 0 else result)
    if sys.argv[1] == "--application":
        result = run_application(*sys.argv[2:])
        raise SystemExit(128 - result if result < 0 else result)
    # xinit reports the server's status. Record the XFCE client's status separately.
    status_path, dbus_session, *client = sys.argv[1:]
    result = subprocess.run([
        dbus_session, "--", sys.executable, "-m", "media_center.xfce_session",
        *client,
    ]).returncode
    status = 128 - result if result < 0 else result
    Path(status_path).write_text(str(status), encoding="ascii")
    raise SystemExit(status)
