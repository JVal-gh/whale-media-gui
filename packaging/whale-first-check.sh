#!/bin/bash
set -e
# The supervisor stays attached to tty3 across XFCE, failsafe and Cage handoffs.
if ! pgrep -t tty3 -u '@USER@' -f '^/usr/bin/python3 -m media_center[.]supervisor --platform eglfs( |$)' >/dev/null; then
    systemctl set-default graphical.target
    kbd_mode -f -u -C /dev/tty3 || :
    systemctl start lightdm.service
fi
rm -f /var/lib/whale-first-pending
