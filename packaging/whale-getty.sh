#!/bin/bash
# Called by getty@tty3, before the user's login session exists.
if [[ $(systemctl get-default) == multi-user.target &&
      $(systemctl is-active lightdm.service) == inactive ]] && /usr/bin/chvt 3; then
    if [[ @AUTO@ == yes ]] && mkdir -m 700 /run/whale-login-once; then
        exec /sbin/agetty --autologin '@USER@' --noreset --noclear - "${TERM:-linux}"
    fi
fi
exec /sbin/agetty --noreset --noclear - "${TERM:-linux}"
