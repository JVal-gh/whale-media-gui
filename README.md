# Whale Media GUI

<img src="src/media_center/assets/whale-logo.png" alt="Whale Media GUI" width="160">

[English](README.md) | [Español](README.es.md)

[Version 0.0.11](CHANGELOG.md#v0011) adds [native EGLFS login](docs/NATIVE_LOGIN.md) on tty3 with optional automatic login and a return path to LightDM. The previous main branch remains available as `legacy`.

[Version 0.0.13](CHANGELOG.md#v0013) integrates `labwc` + `kiosk_bar` + WPE/Cog (`--web-kiosk`), fixes the last black frame on supervised handoff, freezes QML carousel motion while suspended, and loads the About page on demand.

[Version 0.0.14.4](CHANGELOG.md#v00144) restores the header date and adds an optional **Host/IP** toggle in Settings, unifies `activeFillColor` selection highlights across all QML overlays, fixes updater rollback metadata and `44` restarts, adds a sudo authentication modal with on-screen keyboard, opens the on-screen keyboard for Settings text fields with Xbox controllers, and fixes Cog/Bluetooth Xbox input (`B` back, `BTN_THUMBR` right-click, `BTN_MIDDLE`, `ABS_RZ` scroll fallback).

[Version 0.0.14.3](CHANGELOG.md#v00143) adds an in-UI repository updater (`⚙` → Updates) with pre-validation, atomic switching (`current`/`previous` or `rollback/previous`), always-available offline rollback and automatic supervisor rollback on failed boot, moves **Cerrar sesión** (`logout`) into Options, and styles the expanded `⚙` button with a darker accent shade distinct from the focused dropdown item.

[Version 0.0.14.2](CHANGELOG.md#v00142) fixes the Qt Quick OpenGL GIL deadlock (`QSG_RENDER_LOOP=basic`), resolves post-QML-migration bugs (Wayland physical keyboard focus, bottom-right controller widget, vertically centered carousel, gear menu animations with dynamic accent color, continuous 24×17 RGB/HEX color picker, volume configurator launch, and `QSettings`/tile persistence), redesigns multi-option menus, and adds Cog web zoom (`Ctrl+equal`/`minus`/`0`), Moonlight HiDPI scaling (`1.35x` default), and per-theme particle sizing (`50%`–`500%`) with hold-to-repeat and prerender confirmation/progress.

[Version 0.0.14.1](CHANGELOG.md#v00141) switches the default host to pure `QQuickWindow` (`QuickWindow` on `QGuiApplication`, `--legacy-window` retained temporarily) with QML background/particles (`Whale.Background 1.0`), self-contained QML overlays (`Whale.Overlays 1.0`), zero `QtWidgets`/`QtQuickWidgets` loaded at default startup, and full focus/sleep/handoff/`SIGUSR1` parity verified on Windows and NUC.

[Version 0.0.14](CHANGELOG.md#v0014) consolidates both **Classic** and **Carrusel** views onto a single Qt Quick/QML engine (`WhaleController` + `TileListModel` + `ThemeMetrics.qml`) with automatic `QT_QUICK_BACKEND=software` fallback, extracts the tile catalog, dialogs, X11/XTest wrapper and decoupled system layer (`system_layer.py`), and validates responsive scaling from `720p` to `2160p` in VNC `:2`.

[Version 0.0.13.4](CHANGELOG.md#v00134) fixes the XFCE floating menu crash, unifies the on-screen keyboard backend across Qt and Wayland/Cog (`keyboard_backend.py`, decoupled `FloatingKeyboard`, `Keyboard` close-on-accept option), and adds Xbox controller navigation and pointer support in Cog (`evdev` + `uinput`, `72-whale-uinput.rules`).

[Version 0.0.13.3a](CHANGELOG.md#v00133a) adds the optional HTTPS LAN proxy for Portainer (`opt/portainer-lan-proxy/`) with local CA and Cockpit integration, fixes Xbox controller detection, battery display and `B`-button close in the floating desktop menu (`Ctrl+Alt+M`), and builds on `0.0.13.3` QoS hardening.

The current `refactor/stability` branch adds exclusive ownership of the physical EGLFS output, recovery after startup, cleanup of XFCE and `labwc` descendants, and controller capture policies for each session. Controller discovery skips unrelated devices through sysfs. In the NUC test without an accessible Xbox controller, the 95th-percentile scan time fell from 52.052 ms to 1.686 ms. See the [supervisor guide](docs/SUPERVISOR.md) for the test conditions and [native login guide](docs/NATIVE_LOGIN.md) for setup and recovery.

Whale Media GUI is a fullscreen media center for Debian and XFCE, built with Python and PySide6. Navigate with an Xbox controller, keyboard or mouse.

Created by [JVal-gh](https://github.com/JVal-gh), with development assistance from Codex, Claude and Gemini/Antigravity.

## Features

- **Interface:** Classic and Carrusel layouts, responsive scaling, customizable accent colors and backgrounds. Backgrounds include images, the system wallpaper, live particles and prerendered particles.
- **Tiles:** Manage commands, executables, icons and launch behavior. Reorder tiles in the carousel and protect integrated actions.
- **Controller:** Exclusive navigation in Media Center, desktop control, configurable mappings and automatic Xbox controller switching with an attempt to restore the previous connection on failure.
- **Bluetooth:** Integrated device management, pairing and file transfer tools.
- **Text entry:** A reusable on-screen keyboard with controller navigation, symbols and editing.
- **System:** Storage indicators, an integrated image browser, Spanish and English interface languages, and confirmation screens for power actions.

## Installation

From the project directory in a Debian 13 XFCE/X11 terminal, run as your desktop user with sudo access.

```bash
bash install.sh
```

For a dedicated TV, use `bash install.sh --eglfs`. Add `--autologin` only if anyone with physical access may use your account. Restore managed graphical boot with `bash install.sh --x11`. Reboot manually after a mode change. The plain installer preserves the current boot mode.

Open **Whale Media GUI** from Applications or the desktop. The installer sets up Blueman, BlueZ, the Xbox monitor, OpenGL, Firefox ESR and Moonlight. It prepares the automount helper without choosing a disk. Use `bash install.sh --dry-run` to simulate APT or `--without-moonlight` to skip Flatpak. Jellyfin can be added later with the tile manager. See [dependencies.md](dependencies.md) for details.

## Manual setup

Debian with an X11/XFCE session is the supported environment. The main dependencies are Python 3.11+, PySide6, python3-evdev, BlueZ, python3-dbus, python3-gi, X11/XTest libraries and x11-utils. Additional integration may require systemd, xdg-utils, XFCE settings and session tools, BlueZ OBEX and audio utilities.

For a manual installation, follow [dependencies.md](dependencies.md).

## Run

The regular launcher opens Whale in the active graphical session. For supervised startup, manual X11 fallback or on-demand XFCE, see [Whale supervisor](docs/SUPERVISOR.md).

```bash
PYTHONPATH=src python3 -m media_center --config config/defaults.toml
```

Use the D-pad or stick to navigate, A to select and B to go back. F11 toggles fullscreen. Both **Classic** and **Carrusel** use the unified Qt Quick/QML engine with `QT_QUICK_BACKEND=software` as fallback when GPU acceleration is unavailable.

On the desktop, click a text field with the controller to open the keyboard. Press **Esc** to close it. If the app does not expose the field through AT-SPI, press **View + Menu** or **Ctrl + Alt + M** and choose **Open keyboard**.

## Configuration

Edit `~/.config/media-center-ui/defaults.toml` after installation or `config/defaults.toml` when running from source. Use the tile manager for saved commands and URLs. Power actions use the session's system authorization policy.

The passive Xbox monitor is provided in `packaging/systemd/whale-controller-monitor.service`. Review its project path before installing it as a user service. Input access requires appropriate permissions on the controller's event devices.

## Volume automount

The independent systemd monitor is in `ops/ssd-monitor/`. The standalone configurator detects volumes and exports JSON:

```bash
python3 tools/ssd-configurator.py
```

For an existing installation, update the monitor with `sudo bash ops/ssd-monitor/update.sh` and install the helper with `sudo install -o root -g root -m 755 ops/ssd-monitor/configure.py /usr/local/libexec/media-ssd-configure`.
The helper updates the matching fstab entry and restarts the monitor. Unmount the previous volume before changing it. Backups of fstab are retained.
The original installer targets a specific NTFS UUID and mount point. Review these settings and UID/GID 1000 before installing on another machine. Exporting JSON alone does not change the system.

## Optional LAN proxy for Portainer

If you run Portainer locally (`:9443`), its self-signed certificate (`SAN: localhost, 0.0.0.0`) causes TLS errors when opened over the LAN IP in the WPE/Cog kiosk or from other devices. The optional installer in [opt/portainer-lan-proxy/](opt/portainer-lan-proxy/README.md) configures an `nginx` HTTPS reverse proxy as a user `systemd` service backed by a system-trusted local CA:

```bash
bash opt/portainer-lan-proxy/install.sh --dry-run
bash opt/portainer-lan-proxy/install.sh
```

It is not invoked by `install.sh` and can be reverted with `bash opt/portainer-lan-proxy/install.sh --uninstall`.

## Releases and license

See [CHANGELOG.md](CHANGELOG.md) for changes. The project is distributed under GPLv3. Third-party assets retain their respective licenses and trademarks. Asset sources are listed in `src/media_center/assets/brand-sources.txt`.
