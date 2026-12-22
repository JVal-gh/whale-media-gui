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
export PYTHONPATH="$PWD/src" QT_QPA_EGLFS_INTEGRATION=eglfs_kms
# Qt's evdev discovery supports multiple standard keyboards and mice.
export QT_QPA_EGLFS_NO_LIBINPUT=1
args=(--platform eglfs --xfce-on-demand --fallback-x11 --config "$HOME/.config/media-center-ui/defaults.toml")
if command -v cage >/dev/null && command -v flatpak >/dev/null; then
    args+=(--moonlight-cage)
fi
restore=(sudo -n /usr/bin/kbd_mode -f -u -C /dev/tty3)
status=1
if "${restore[@]}"; then
    /usr/bin/python3 -m media_center.supervisor "${args[@]}"
    status=$?
    "${restore[@]}" || status=1
fi
if ((status != 0)); then
    sudo -n /usr/bin/systemctl --no-ask-password start lightdm.service
fi
exit "$status"
