"""Shared command and X11 application shortcut for the volume configurator."""

from pathlib import Path
import sys


VOLUME_ARGS = ("-m", "media_center.tools.volume_configurator")
VOLUME_OPTION_ID = "options:volumes"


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
