# Installed as /etc/profile.d/whale-native.sh for one local user.
if [ "${USER:-}" = '@USER@' ] && [ "${XDG_SESSION_TYPE:-}" = tty ] &&
   [ "${XDG_VTNR:-}" = 3 ] && [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}${SSH_CONNECTION:-}" ] &&
   [ "$(tty)" = /dev/tty3 ] && [ "$(systemctl get-default)" = multi-user.target ]; then
    if [ -r "$HOME/.local/share/whale-media-gui/current/whale-login.sh" ]; then
        exec /bin/bash "$HOME/.local/share/whale-media-gui/current/whale-login.sh"
    fi
    exec sudo -n /usr/bin/systemctl --no-ask-password start lightdm.service
fi
