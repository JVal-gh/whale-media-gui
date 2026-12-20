# Whale Media GUI

<img src="src/media_center/assets/whale-logo.png" alt="Whale Media GUI" width="160">

[English](README.md) | [Español](README.es.md)

Whale Media GUI is a fullscreen media center for Debian and XFCE, built with Python and PySide6. Navigate with an Xbox controller, keyboard or mouse.

## Features

- **Interface:** Classic and Carrusel layouts, responsive scaling, customizable accent colors and backgrounds. Backgrounds include images, the system wallpaper, live particles and prerendered particles.
- **Tiles:** Manage commands, executables, icons and launch behavior. Reorder tiles in the carousel and protect integrated actions.
- **Controller:** Exclusive navigation in Media Center, desktop control, configurable mappings and automatic Xbox controller switching with an attempt to restore the previous connection on failure.
- **Bluetooth:** Integrated device management, pairing and file transfer tools.
- **Text entry:** A reusable on-screen keyboard with controller navigation, symbols and editing.
- **System:** Storage indicators, an integrated image browser, Spanish and English interface languages, and confirmation screens for power actions.

## Requirements

Debian with an X11/XFCE session is the supported environment. The main dependencies are Python 3.11+, PySide6, python3-evdev, BlueZ, python3-dbus, python3-gi, X11/XTest libraries and x11-utils. Additional integration may require systemd, xdg-utils, XFCE settings and session tools, BlueZ OBEX and audio utilities.

See [dependencies.md](dependencies.md) for installation commands and the Debian package list. Moonlight, Jellyfin and other external services are optional and must be configured separately.

```bash
sudo apt install python3-pyside6.qtwidgets python3-evdev python3-dbus python3-gi bluez x11-utils libx11-6 libxtst6
```

## Run

```bash
PYTHONPATH=src python3 -m media_center --config config/defaults.toml
```

Use the D-pad or stick to navigate, A to select and B to go back. F11 toggles fullscreen. The desktop shortcut panel provides a way to return to Media Center and open the keyboard.

## Configuration

Edit `config/defaults.toml` for application commands and URLs. The tile manager can also configure commands and executables from the interface. Power commands using `sudo -n` require a restricted sudoers rule.

The passive Xbox monitor is provided in `packaging/systemd/whale-controller-monitor.service`. Review its project path before installing it as a user service. Input access requires appropriate permissions on the controller's event devices.

## Volume automount

The independent systemd monitor is in `ops/ssd-monitor/`. The standalone configurator detects volumes and exports JSON:

```bash
python3 tools/ssd-configurator.py
```

For an existing installation, update the monitor with `sudo bash ops/ssd-monitor/update.sh` and install the helper with `sudo install -o root -g root -m 755 ops/ssd-monitor/configure.py /usr/local/libexec/media-ssd-configure`.
The helper updates the matching fstab entry and restarts the monitor. Unmount the previous volume before changing it. Backups of fstab are retained.
The original installer targets a specific NTFS UUID and mount point. Review these settings and UID/GID 1000 before installing on another machine. Exporting JSON alone does not change the system.

## Releases and license

See [CHANGELOG.md](CHANGELOG.md) for changes. The project is distributed under GPLv3. Third-party assets retain their respective licenses and trademarks. Asset sources are listed in `src/media_center/assets/brand-sources.txt`.
