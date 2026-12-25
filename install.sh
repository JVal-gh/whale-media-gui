#!/bin/bash
# Debian 13 / XFCE. Run from the target user's graphical session.
set -euo pipefail
cd -- "$(dirname -- "$0")"
fail() { echo "Whale: $*" >&2; exit 1; }
moonlight=yes
dry=no
boot=keep
auto=no
while (($#)); do
    case "$1" in
        --eglfs|--x11)
            [[ $boot == keep ]] || fail "Selecciona un solo modo de arranque."
            boot=${1#--} ;;
        --autologin) auto=yes ;;
        --dry-run) dry=yes ;;
        --without-moonlight) moonlight=no ;;
        -h|--help) echo "bash install.sh [--dry-run] [--without-moonlight] [--eglfs [--autologin] | --x11]"; exit 0 ;;
        *) fail "Opción desconocida: $1" ;;
    esac
    shift
done
((EUID != 0)) || fail "Ejecuta bash install.sh como usuario, sin sudo."
. /etc/os-release
[[ $ID == debian && $VERSION_ID == 13 ]] || fail "Este instalador está preparado para Debian 13."
[[ $auto == no || $boot == eglfs ]] || fail "--autologin requiere --eglfs"
if [[ $boot == x11 ]]; then
    if [[ $dry == yes ]]; then echo "Restaurar LightDM sin cambiar la sesión actual"; exit 0; fi
    sudo bash packaging/native-setup.sh x11
    echo "LightDM se iniciará en el siguiente arranque."
    exit 0
fi
app="$HOME/.local/share/whale-media-gui"
config="$HOME/.config/media-center-ui/defaults.toml"
unit=whale-controller-monitor.service
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
packages=(
    python3 python3-pyside6.qtcore python3-pyside6.qtgui python3-pyside6.qtwidgets
    python3-pyside6.qtsvg python3-pyside6.qtopengl python3-pyside6.qtopenglwidgets
    python3-pyside6.qtquickwidgets
    qml6-module-qtquick qml6-module-qtquick-window qml6-module-qtqml
    qml6-module-qtqml-models qml6-module-qtqml-workerscript
    python3-evdev python3-dbus python3-gi gir1.2-glib-2.0 gir1.2-atspi-2.0 at-spi2-core qt6-qpa-plugins
    blueman bluez bluez-obexd upower pulseaudio-utils dbus-user-session
    libx11-6 libxtst6 libxfixes3 x11-utils iproute2 util-linux xdg-utils xdg-user-dirs
    xfce4-settings xfce4-session xfce4-terminal xfwm4 xfconf polkitd mate-polkit
    fonts-dejavu-core fonts-noto-color-emoji desktop-file-utils
    labwc cog gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 gstreamer1.0-plugins-bad
    udev libgl1 libgl1-mesa-dri ntfs-3g libglib2.0-bin
)
if dpkg-query -W -f='${db:Status-Status}' pulseaudio 2>/dev/null | grep -qx installed; then
    packages+=(pulseaudio-module-bluetooth)
else
    packages+=(pipewire-audio libspa-0.2-bluetooth)
fi
if [[ $moonlight == yes ]]; then packages+=(flatpak ca-certificates); fi
if [[ $boot == eglfs ]]; then
    packages+=(kbd xinit xauth xserver-xorg dbus-daemon libqt6opengl6 procps)
    echo "EGLFS tty3. Inicio automático: $auto"
fi
if [[ $dry == yes ]]; then
    echo "Destino: $app. Monitor: $units/$unit. Moonlight: $moonlight"
    exec apt-get -s --no-remove install "${packages[@]}"
fi
[[ -n ${DISPLAY:-} ]] || fail "Abre una terminal en la sesión XFCE/X11 de destino."
systemctl --user show-environment >/dev/null || fail "No se puede acceder a systemd de usuario."
command -v sudo >/dev/null || fail "Este usuario necesita sudo."
if [[ $boot == eglfs ]]; then
    drm_found=no
    for card in /dev/dri/card[0-9]*; do
        if [[ -c $card && ${card##*/} =~ ^card[0-9]+$ ]]; then
            drm_found=yes
            break
        fi
    done
    [[ $drm_found == yes ]] || fail "No se detecta un dispositivo DRM."
    systemctl is-active --quiet lightdm.service || fail "Se requiere LightDM activo."
    for entry in "${XDG_CONFIG_HOME:-$HOME/.config}"/autostart/*.desktop; do
        [[ -f $entry ]] || continue
        grep -Eiq '^(Hidden=true|X-GNOME-Autostart-enabled=false)$' "$entry" && continue
        if grep -Esq '^Exec=.*(media_center|whale-media-gui)' "$entry"; then
            fail "Desactiva el inicio automático de Whale en XFCE antes de activar EGLFS."
        fi
    done
    if [[ $auto == yes ]]; then echo "Aviso: cualquier persona con acceso físico podrá usar tu sesión."; fi
fi
sudo -v
sudo apt-get update
sudo apt-get install -y --no-remove "${packages[@]}"
sudo systemctl enable --now bluetooth.service
systemctl --user daemon-reload
systemctl --user start obex.service
# logind grants access only in an active seat. Never grant the input group.
sudo install -o root -g root -m 644 packaging/70-whale-xbox.rules /etc/udev/rules.d/
sudo install -o root -g root -m 644 packaging/72-whale-uinput.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --action=change --subsystem-match=input --property-match=ID_INPUT_JOYSTICK=1
sudo udevadm trigger --action=change --subsystem-match=misc --sysname-match=uinput
sudo udevadm settle --timeout=15
command -v blueman-manager >/dev/null || fail "No se encuentra Blueman."

# Install the independent helper without selecting a disk or editing fstab.
monitor=media-ssd-monitor.service
if [[ ! -e /etc/systemd/system/$monitor && ! -e /etc/media-ssd-monitor.json &&
      ! -e /usr/local/libexec/media-ssd-monitor.py && ! -e /usr/local/libexec/media-ssd-configure ]]; then
    sudo install -D -o root -g root -m 755 ops/ssd-monitor/configure.py /usr/local/libexec/media-ssd-configure
    sudo install -o root -g root -m 755 ops/ssd-monitor/media-ssd-monitor.py /usr/local/libexec/
    sudo install -D -o root -g root -m 644 packaging/volume-condition.conf "/etc/systemd/system/$monitor.d/whale.conf"
    sudo install -o root -g root -m 644 "ops/ssd-monitor/$monitor" /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable "$monitor"
else
    echo "Se conserva la instalación de automontaje existente."
    if [[ ! -x /usr/local/libexec/media-ssd-configure || ! -x /usr/local/libexec/media-ssd-monitor.py || ! -f /etc/systemd/system/$monitor ]]; then
        echo "Aviso: instalación de automontaje incompleta. Revisa ops/ssd-monitor antes de aplicar cambios."
    fi
fi

if [[ $moonlight == yes ]] && ! flatpak info com.moonlight_stream.Moonlight >/dev/null 2>&1; then
    flatpak remote-add --user --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
    flatpak install --user -y flathub com.moonlight_stream.Moonlight
fi

mkdir -p "$app" "$units" "$apps" "$(dirname "$config")" "$HOME/.local/bin"
stage=$(mktemp -d "$app/build.XXXXXXXX")
mkdir "$stage/src"
install -m 755 packaging/whale-login.sh "$stage/"
tar -C src --exclude=__pycache__ --exclude=_qt_gl -cf - media_center | tar -C "$stage/src" -xf -
if [[ -f pyproject.toml ]]; then
    install -m 644 pyproject.toml "$stage/"
fi
/usr/bin/python3 - "$stage" <<'PY'
from datetime import datetime, timezone
import hashlib, json, sys, tomllib
from pathlib import Path
stage = Path(sys.argv[1])
repo = Path.cwd()
version = ""
pyproject = repo / "pyproject.toml"
if pyproject.is_file():
    version = str(tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {}).get("version", "")).strip()
tracked = (
    "install.sh",
    "packaging/70-whale-xbox.rules",
    "packaging/72-whale-uinput.rules",
    "packaging/systemd/whale-controller-monitor.service",
)
hashes = {}
for rel in tracked:
    path = repo / rel
    if path.is_file():
        hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
meta = {
    "version": version,
    "ref": f"v{version}" if version else "",
    "commit": "",
    "channel": "install",
    "installed_at": datetime.now(timezone.utc).isoformat(),
    "system_files_sha256": hashes,
}
(stage / "release.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
PY
if [[ ! -e $config ]]; then
    /usr/bin/python3 - "$config" <<'PY'
import sys, tomllib
from pathlib import Path
text = Path("config/defaults.toml").read_text()
tomllib.loads(text)
with open(sys.argv[1], "x") as f:
    f.write(text)
PY
fi
PYTHONPATH="$stage/src" /usr/bin/python3 - "$config" <<'PY'
import dbus, evdev, gi, sys
from PySide6 import QtOpenGLWidgets, QtQuickWidgets, QtSvg
from media_center.config import load_config
from media_center.ui.main_window import DEFAULT_APP_ITEMS
load_config(sys.argv[1])
assert all(len(item) == 4 for item in DEFAULT_APP_ITEMS)
PY
if [[ -L $app/current ]]; then
    ln -sfnT "$(readlink "$app/current")" "$app/previous"
fi
ln -sfnT "$stage" "$app/current"
install -m 755 packaging/whale-media-gui "$HOME/.local/bin/"
install -m 755 packaging/whale-volume-configurator "$HOME/.local/bin/"
if [[ -f $units/$unit ]] && ! cmp -s "$units/$unit" packaging/systemd/"$unit"; then
    cp -n "$units/$unit" "$units/$unit.before-whale"
fi
install -m 644 packaging/systemd/"$unit" "$units/"
systemctl --user daemon-reload
systemctl --user enable "$unit"
systemctl --user restart "$unit"
systemctl --user is-active --quiet "$unit" || fail "El monitor del mando no arrancó."

entry="$apps/whale-media-gui.desktop"
cat > "$entry" <<EOF
[Desktop Entry]
Type=Application
Name=Whale Media GUI
Exec="$HOME/.local/bin/whale-media-gui"
Icon=$app/current/src/media_center/assets/whale-logo.png
Terminal=false
Categories=AudioVideo;Player;
EOF
desktop-file-validate "$entry"
PYTHONPATH="$stage/src" /usr/bin/python3 -m media_center.volume_launch "$apps" "$HOME/.local/bin/whale-volume-configurator"
volume_entry="$apps/whale-volume-configurator.desktop"
desktop-file-validate "$volume_entry"
desktop=$(xdg-user-dir DESKTOP)
if [[ -d $desktop && $desktop != "$HOME" ]]; then
    install -m 755 "$entry" "$desktop/"
    gio set "$desktop/whale-media-gui.desktop" metadata::trusted true 2>/dev/null || true
    install -m 755 "$volume_entry" "$desktop/"
    gio set "$desktop/whale-volume-configurator.desktop" metadata::trusted true 2>/dev/null || true
fi
if ! timeout 6 bluetoothctl list | grep -q .; then echo "Aviso: no se detecta un adaptador Bluetooth."; fi
echo "Whale instalado. Ábrelo desde Aplicaciones o ejecuta ~/.local/bin/whale-media-gui"
echo "Configuración: $config"

if [[ $boot == eglfs ]]; then
    PYTHONPATH="$stage/src" /usr/bin/python3 -m media_center.supervisor --help >/dev/null
    sudo bash packaging/native-setup.sh eglfs "$auto"
    echo "EGLFS se activará al reiniciar. Para volver a LightDM: bash install.sh --x11"
fi
