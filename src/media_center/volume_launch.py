"""Shared command and X11 application shortcut for the volume configurator."""

import os
from pathlib import Path
import sys

from .handoff import ACTIONS_ENV, CONTROLLER_POLICY_ENV


VOLUME_ARGS = ("-m", "media_center.tools.volume_configurator")
VOLUME_OPTION_ID = "options:volumes"


def launch_volume_configurator(window) -> bool:
    """Launch the volume configurator via handoff or ApplicationService."""
    if "volumes" in os.environ.get(ACTIONS_ENV, "").split(","):
        if hasattr(window, "request_handoff"):
            return bool(window.request_handoff("volumes", VOLUME_OPTION_ID))
    if getattr(window, "native_display", False):
        if hasattr(window, "show_runtime_notice"):
            window.show_runtime_notice("La configuración de volúmenes requiere X11.")
        return False
    if getattr(window, "external_active", False):
        return False
    capture_allowed = bool(getattr(getattr(window, "controller", None), "capture_allowed", False))
    env = dict(os.environ)
    env[CONTROLLER_POLICY_ENV] = "enabled" if capture_allowed else "disabled"
    argv = [sys.executable, *VOLUME_ARGS]
    service = getattr(window, "service", None)
    if service is None:
        raise RuntimeError("No hay servicio de aplicaciones disponible para abrir el configurador.")
    if service.launch(argv, wait=True, env=env):
        window.external_active = True
        if hasattr(window, "_sync_capture"):
            window._sync_capture()
        whale = getattr(window, "whale_controller", None)
        if whale is not None:
            whale.set_suspended(True)
        if hasattr(window, "showMinimized"):
            window.showMinimized()
        return True
    return False


def write_shortcut(directory: Path, command: list[str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    # Desktop Entry Exec uses its own quoting and expands percent field codes.
    def quote(arg: str) -> str:
        for character in ('\\', '"', '`', '$'):
            arg = arg.replace(character, '\\' + character)
        arg = arg.replace("\\", "\\\\").replace("%", "%%")
        return f'"{arg}"'

    exec_line = " ".join(quote(arg) for arg in command)
    (directory / "whale-volume-configurator.desktop").write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Automatic Mount Volume\n"
        "Name[es]=Volumen de automontaje\n"
        f"Exec={exec_line}\n"
        "Icon=drive-harddisk\n"
        "Terminal=false\n"
        "Categories=Settings;HardwareSettings;\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    write_shortcut(Path(sys.argv[1]), sys.argv[2:])
