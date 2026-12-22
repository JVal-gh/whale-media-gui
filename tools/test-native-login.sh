#!/bin/bash
# Non-privileged tests. Exercise real setup/rollback with a private filesystem
# prefix and stubbed system services. No host files or boot settings change.
set -euo pipefail
(( EUID != 0 )) || exit 2
cd "$(dirname "$0")/../packaging"
for f in ../install.sh *.sh; do bash -n "$f"; done
sh -n whale-profile.sh
tmpdir=$(mktemp -d)
trap 'rm -rf -- "$tmpdir"' EXIT
export SUDO_USER=whaletest
export root="$tmpdir/root"
mkdir -p "$root"/{var/lib,etc/{systemd/system,profile.d,sudoers.d,udev/rules.d},usr/local/sbin}
cp -r systemd *.sh *.rules "$tmpdir/"
cd "$tmpdir"
sed -i -e 's/EUID == 0/EUID != 0/' -e 's|/etc/|$root/etc/|g;s|/usr/local/|$root/usr/local/|g;s|/var/lib/|$root/var/lib/|g' native-setup.sh
sed -i 's|/var/lib/|$root/var/lib/|g' whale-first-check.sh
systemctl() {
    echo "$*" >> "$root/log"
    case "$*" in
        get-default) echo graphical.target ;;
        is-enabled\ getty*) echo disabled; return 1 ;;
        *) return 0 ;;
    esac
}
getent() { echo 'whaletest:x:123:123::/home/whaletest:/bin/bash'; }
systemd-analyze() { [[ ${FAIL_VERIFY:-no} == no ]]; }
udevadm() { :; }
visudo() { :; }
pgrep() { [[ $* == *media_center*supervisor* && ${RUNNING:-no} == yes ]]; }
kbd_mode() { :; }
export -f systemctl getent systemd-analyze udevadm visudo pgrep kbd_mode
setup() { bash native-setup.sh "$@"; }
setup eglfs yes
grep -q 'autologin.*whaletest' "$root/usr/local/sbin/whale-getty"
test -f "$root/var/lib/whale-first-pending"
if setup eglfs yes; then exit 1; fi
RUNNING=yes bash "$root/usr/local/sbin/whale-first-check"
test ! -e "$root/var/lib/whale-first-pending"
if grep -q graphical.target "$root/log"; then exit 1; fi
RUNNING=no bash "$root/usr/local/sbin/whale-first-check"
grep -q 'start lightdm.service' "$root/log"
setup x11
test ! -e "$root/etc/sudoers.d/whale-tty3"
setup eglfs no
test ! -e "$root/var/lib/whale-first-pending"
setup x11
if FAIL_VERIFY=yes bash native-setup.sh eglfs yes; then exit 1; fi
test ! -e "$root/var/lib/whale-native"
test ! -e "$root/usr/local/sbin/whale-getty"
echo "Native login tests passed"
