# Dependencies

Whale Media GUI targets Debian 13 with an X11/XFCE session. The application uses the system Python for access to Debian's D-Bus and GObject bindings. See [Español](#español) below.

## Installation

Install the core interface and controller packages:

```bash
sudo apt update
sudo apt install python3 python3-pyside6.qtcore python3-pyside6.qtgui \
  python3-pyside6.qtwidgets python3-pyside6.qtsvg python3-evdev \
  python3-dbus python3-gi bluez libx11-6 libxtst6 libxfixes3 \
  x11-utils iproute2 util-linux xdg-utils
```

For the supported desktop integration:

```bash
sudo apt install xfce4 xfce4-settings xfce4-session xfce4-terminal \
  xfconf lightdm systemd sudo fonts-dejavu-core
```

Use the system interpreter to run the project from its root:

```bash
PYTHONPATH=src /usr/bin/python3 -m media_center --config config/defaults.toml
```

If using a virtual environment, create it with `--system-site-packages` to access the Debian D-Bus, GI and evdev modules. PySide6 can also be installed from the project's Python dependencies.

## Optional integrations

Bluetooth file transfer, audio profiles and battery reporting use these packages where applicable:

```bash
sudo apt install bluez-obexd pulseaudio-utils upower
```

For the configured Moonlight Flatpak and Firefox kiosk:

```bash
sudo apt install flatpak firefox-esr
flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install flathub com.moonlight_stream.Moonlight
```

The kiosk launcher currently calls `firefox`. If Debian provides only `firefox-esr`, adjust the launcher or install a compatible Firefox build. Jellyfin is an external server; configure its URL in `config/defaults.toml` and set a default browser.

## Permissions and services

- The user needs read access to the Xbox controller's `/dev/input/event*` device. Check `id` and `ls -l /dev/input/event*`. Configure a narrowly scoped udev rule for the actual controller model if needed. Avoid granting access to all input devices.
- Bluetooth needs a working adapter, BlueZ and system D-Bus access. The graphical session needs `DISPLAY` and X11 authorization.
- Shutdown and reboot commands using `sudo -n` require a narrowly scoped sudoers rule for the configured commands.
- The passive controller monitor can be installed as a user service after placing the project at `~/media-center-ui` or adjusting the unit's `ExecStart`:

```bash
mkdir -p ~/.config/systemd/user
cp packaging/systemd/whale-controller-monitor.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now whale-controller-monitor.service
```

The independent volume monitor and administrative helper are in `ops/ssd-monitor/`. The original installer targets a specific UUID and `/mnt/media`. Review the scripts and fstab before running them. For an existing installation, see the volume automount section of the [README](README.md).

## Verification

```bash
/usr/bin/python3 -c 'import PySide6, evdev, dbus, gi; print("Python modules OK")'
bluetoothctl --version
systemctl --user status whale-controller-monitor.service
```

## Español

Instala los paquetes principales y los de integración con XFCE mediante los comandos de las secciones anteriores. El entorno compatible es Debian 13 con X11/XFCE. Usa `/usr/bin/python3` para acceder a D-Bus, GI y evdev.

El mando necesita permisos de lectura sobre su dispositivo de entrada. Bluetooth requiere un adaptador activo y acceso a D-Bus. Los comandos de apagado y reinicio con `sudo -n` necesitan una regla limitada a esos comandos.

Moonlight, Firefox, las utilidades de audio y el monitor de batería son integraciones opcionales. Jellyfin se configura como servidor externo. Revisa las rutas del servicio de usuario y los valores del SSD antes de instalar los monitores.
