#!/bin/bash
set -u
[[ $EUID != 0 && $(tty) == /dev/tty3 && ${XDG_VTNR:-} == 3 &&
   ${XDG_SESSION_TYPE:-} == tty && -z ${SSH_CONNECTION:-}${DISPLAY:-}${WAYLAND_DISPLAY:-} &&
   $(cat /sys/class/tty/tty0/active) == tty3 &&
   $(systemctl get-default) == multi-user.target &&
   $(systemctl is-active lightdm.service) == inactive ]] || exit 2

cd "$HOME/.local/share/whale-media-gui/current" || {
    sudo -n /usr/bin/systemctl --no-ask-password start lightdm.service
    exit 1
}
export PYTHONPATH="$PWD/src" QT_QPA_EGLFS_INTEGRATION=eglfs_kms QT_QPA_EGLFS_HIDECURSOR=1
# Qt's evdev discovery supports multiple standard keyboards and mice.
export QT_QPA_EGLFS_NO_LIBINPUT=1
args=(--platform eglfs --prepare-tty3 --xfce-on-demand --fallback-x11 --config "$HOME/.config/media-center-ui/defaults.toml")
if command -v labwc >/dev/null && command -v flatpak >/dev/null; then
    args+=(--moonlight-labwc)
fi
if command -v labwc >/dev/null && command -v cog >/dev/null; then
    args+=(--web-kiosk)
fi
/usr/bin/python3 -m media_center.supervisor "${args[@]}"
status=$?
# A running supervisor still owns this output and controls the keyboard mode.
if ((status != 0 && status != 75)); then
    sudo -n /usr/bin/systemctl --no-ask-password start lightdm.service
fi
exit "$status"
