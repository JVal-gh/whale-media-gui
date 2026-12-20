# Whale Media GUI

![Whale Media GUI](src/media_center/assets/whale-logo.png)

[English](README.md) | [Español](README.es.md)

A fullscreen media center interface for Debian and XFCE, written in Python and PySide6. It supports keyboard, mouse and Xbox controller navigation.

## Display scaling

The interface scales typography, margins and cards with the window size, using 1920×1080 as its base. Scaling is recalculated when the display or window size changes.

## Themes

**Classic** preserves the original layout. **Carrusel** uses a fixed selection position and an animated horizontal ribbon. The selected theme is saved between launches.

## Requirements

- Python 3.11 or newer
- PySide6
- python3-evdev for exclusive Xbox controller access
- Debian and XFCE for the supported desktop integration

On Debian, install the available system packages:

```bash
sudo apt install python3-pyside6.qtwidgets python3-evdev
```

## Run

From the project directory:

```bash
PYTHONPATH=src python3 -m media_center --config config/defaults.toml
```

Use F11 to toggle fullscreen and Esc to return to the main menu. The controller supports the D-pad and stick for navigation, A to select and B to go back. Exclusive input is released when launching Moonlight and reacquired on return.

The built-in on-screen keyboard is available from the desktop shortcut panel
and text entry fields. It supports controller navigation, symbols and editing.

## Configuration

Edit `config/defaults.toml` to configure application commands and URLs. Jellyfin opens in the configured browser. Shutdown and reboot require an appropriately restricted sudoers rule when configured with `sudo -n`.

## SSD monitor

The independent systemd monitor is located in `ops/ssd-monitor/`. The current installer targets a specific NTFS UUID and mount point. Review these settings before installing it on another machine.

The standalone configuration editor can discover volumes, export JSON
and apply settings through an administrator helper:

```bash
python3 tools/ssd-configurator.py
```

For an existing monitor installation, install the updated monitor with
`sudo bash ops/ssd-monitor/update.sh` and the helper with
`sudo install -o root -g root -m 755 ops/ssd-monitor/configure.py /usr/local/libexec/media-ssd-configure`.
The helper updates the matching fstab entry and restarts the monitor. Unmount
the previous volume before changing it. Backups of fstab are retained.
The original installer targets the original SSD. Review UID/GID 1000 in the
helper for other users. Exporting JSON alone does not change the system.

## System integration

The application does not replace Debian, XFCE, LightDM or BlueZ. Review existing autostart entries before enabling automatic launch.

## License

The project is distributed under GPLv3. Third-party assets retain their respective licenses and trademarks. Asset sources are listed in `src/media_center/assets/brand-sources.txt`.
