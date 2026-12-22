# Dependencies

Whale Media GUI targets Debian 13 with an X11/XFCE session. The application uses the system Python for access to Debian's D-Bus and GObject bindings. See [Español](#español) below.

## Installation

Run `bash install.sh` from the checkout as the intended desktop user with sudo access. It expects Debian 13, XFCE on X11, a user systemd session and internet access. Run `bash install.sh --dry-run` for a read-only APT simulation using current package indexes. The script is the complete package list.

The installer adds Blueman with its standard XFCE autostart, enables Bluetooth, starts OBEX and sets up Bluetooth audio for PulseAudio or PipeWire. It installs Firefox ESR and, unless given `--without-moonlight`, adds Flathub and Moonlight for this user if needed. Pair devices through Bluetooth. A new login may be needed for desktop applets and audio.

Jellyfin is not part of a new installation. Add it later as a custom tile if desired. Repeat the command to update Whale. Existing user configuration, saved tiles and volume installations are preserved. The launcher uses `~/.local/share/whale-media-gui/current`. The previous build is linked as `previous`. Automount stays dormant on a new installation until the user applies a volume in Options.

## Manual setup

Automatic keyboard detection uses AT-SPI and X11. To update an existing manual installation, run `sudo apt install python3-gi gir1.2-atspi-2.0 at-spi2-core x11-utils`.

Install the core interface and controller packages:

```bash
sudo apt update
sudo apt install python3 python3-pyside6.qtcore python3-pyside6.qtgui \
  python3-pyside6.qtwidgets python3-pyside6.qtsvg python3-evdev \
  python3-dbus python3-gi gir1.2-atspi-2.0 at-spi2-core bluez blueman libx11-6 libxtst6 libxfixes3 \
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

### Native supervisor

For [native login](docs/NATIVE_LOGIN.md), `--eglfs` adds KMS support, kbd, procps and Qt 6 QML modules for QtQuick, Window, QtQml, Models and WorkerScript. LightDM must already be enabled and running.

For EGLFS with on-demand XFCE and manual X11 fallback, install `xinit`, `xauth`, `xserver-xorg`, `xfwm4` and `dbus-daemon`. Use `xserver-xephyr` for nested X11 tests, or `labwc`, `cog`, `gtk-layer-shell` (for `kiosk_bar`) and `flatpak` for the Moonlight and `--web-kiosk` Wayland handoffs (`cage` is no longer used in production). See [Whale supervisor](docs/SUPERVISOR.md) for the launch commands and local VT requirements.

### Experimental Qt Quick carousel

To test the accelerated carousel, install `python3-pyside6.qtquickwidgets` and its Debian dependencies. In **Options → Interface**, enable **Experimental Qt Quick carousel** and restart Whale. Uncheck it and restart to restore the normal carousel. The setting is off on new installs. `WHALE_QUICK_CAROUSEL=1` can override it for one launch. The experiment keeps the existing tile selection, order, controller navigation and launch logic, and replaces only the ribbon drawing.

### OpenGL acceleration

Install the Qt OpenGL modules for GPU particle rendering on Debian 13.

```bash
sudo apt install python3-pyside6.qtopengl python3-pyside6.qtopenglwidgets
```

Whale probes the active display at startup. With hardware OpenGL it enables GPU composition for Qt windows. Standard widgets still use CPU painting. Missing optional modules leave particle drawing on the CPU. Disable **Options → Interface → Hardware acceleration** and restart Whale to use CPU rendering. For recovery, start Whale with `WHALE_DISABLE_GPU=1`.

### Desktop services and applications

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

Kiosk mode looks for `firefox` and falls back to `firefox-esr`. Normal web tiles use the default browser.

## Permissions and services

- The user needs read access to the Xbox controller's `/dev/input/event*` device. Check `id` and `ls -l /dev/input/event*`. Configure a narrowly scoped udev rule for the actual controller model if needed. Avoid granting access to all input devices.
- Bluetooth needs a working adapter, BlueZ and system D-Bus access. The graphical session needs `DISPLAY` and X11 authorization.
- The installer uses a udev rule for Xbox joystick events in the active local seat. A virtual VNC session alone may need separate device permissions. Power actions use systemctl and the system authorization policy.
- The installer registers the passive controller monitor. For a manual installation, adjust the unit's `ExecStart` to point to your checkout before running these commands.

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

Para el [inicio nativo](docs/NATIVE_LOGIN.md), `--eglfs` añade soporte KMS, kbd, procps y los módulos QML de Qt 6 para QtQuick, Window, QtQml, Models y WorkerScript. LightDM debe estar habilitado y activo.

Para EGLFS con XFCE bajo demanda y recuperación manual a X11, instala `xinit`, `xauth`, `xserver-xorg`, `xfwm4` y `dbus-daemon`. Usa `xserver-xephyr` para pruebas X11 anidadas, o `labwc`, `cog`, `gtk-layer-shell` (para `kiosk_bar`) y `flatpak` para los traspasos Wayland de Moonlight y `--web-kiosk` (`cage` ya no se usa en producción). Consulta la [guía del supervisor](docs/SUPERVISOR.md) para los comandos y requisitos de la consola local.

La apertura automática del teclado usa AT-SPI y X11. Para actualizar una instalación manual, ejecuta `sudo apt install python3-gi gir1.2-atspi-2.0 at-spi2-core x11-utils`.

Para probar el carrusel experimental con Qt Quick, instala `python3-pyside6.qtquickwidgets` y sus dependencias de Debian. Marca **Opciones → Interfaz → Carrusel Qt Quick experimental** y reinicia Whale. Desmarca la casilla y reinicia para volver al carrusel habitual. El ajuste está desactivado en instalaciones nuevas. `WHALE_QUICK_CAROUSEL=1` permite activarlo solo para un arranque. El experimento reutiliza la selección, el orden, la navegación con mando y la apertura de tiles, cambiando solo el dibujo de la cinta.

Ejecuta `bash install.sh` desde el proyecto en Debian 13 con XFCE/X11, conexión a Internet y una cuenta con sudo y systemd de usuario. Para simular solo APT con los índices locales usa `bash install.sh --dry-run`. El script contiene la lista completa de paquetes.

Configura Blueman con su autoarranque habitual, BlueZ, OBEX, audio Bluetooth, Firefox ESR, el monitor Xbox y Moonlight desde Flathub. Usa `--without-moonlight` para omitir Flatpak. Puede hacer falta volver a iniciar sesión para el audio y el icono de Blueman. Empareja el mando desde Bluetooth. La regla udev da acceso a mandos Xbox en la sesión local activa. Una sesión exclusivamente VNC puede necesitar permisos adicionales.

Jellyfin no forma parte de una instalación nueva. Puedes añadirlo después como tile personalizado. Al repetir la instalación se conservan los ajustes, los tiles y el automontaje existente. En una instalación nueva el monitor de volúmenes espera hasta que apliques un volumen desde Opciones. La aplicación queda en `~/.local/share/whale-media-gui/current` y la compilación anterior en `previous`.

Para acelerar las partículas, instala los módulos del apartado [OpenGL](#opengl-acceleration). Whale comprueba la pantalla al arrancar y activa la composición de ventanas por GPU cuando detecta OpenGL por hardware. Qt sigue pintando los controles convencionales en CPU. Sin los módulos opcionales, las partículas también se dibujan en CPU. Para desactivarlo, desmarca **Opciones → Interfaz → Aceleración por hardware** y reinicia Whale. Si tienes problemas al arrancar, usa `WHALE_DISABLE_GPU=1`.

Instala los paquetes principales y los de integración con XFCE mediante los comandos de las secciones anteriores. El entorno compatible es Debian 13 con X11/XFCE. Usa `/usr/bin/python3` para acceder a D-Bus, GI y evdev.

El mando necesita permisos de lectura sobre su dispositivo de entrada. Bluetooth requiere un adaptador activo y acceso a D-Bus. El apagado y el reinicio usan los permisos del sistema.

Moonlight, Firefox, las utilidades de audio y el monitor de batería son integraciones opcionales. Jellyfin se configura como servidor externo. Revisa las rutas del servicio de usuario y los valores del SSD antes de instalar los monitores.
