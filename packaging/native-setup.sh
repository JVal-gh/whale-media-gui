#!/bin/bash
# Called with sudo by install.sh after the user's build has been verified.
set -Eeuo pipefail
cd "$(dirname "$0")"
account=${SUDO_USER:?Run install.sh as the intended desktop user}
[[ $EUID == 0 && $account =~ ^[a-z_][a-z0-9_-]*$ && $account != root ]] || exit 2
state=/var/lib/whale-native
system=/etc/systemd/system
files=(
    /usr/local/sbin/whale-getty
    /usr/local/sbin/whale-first-check
    /etc/profile.d/whale-native.sh
    /etc/sudoers.d/whale-tty3
    /etc/udev/rules.d/71-whale-rii.rules
    "$system/getty@tty3.service.d/whale.conf"
    "$system/whale-first.service"
    "$system/whale-first.timer"
)
rollback() {
    systemctl set-default graphical.target
    systemctl disable --now whale-first.timer || :
    if [[ $(cat "$state/getty") == disabled ]]; then
        systemctl disable getty@tty3.service
    fi
    rm -f -- "${files[@]}" /var/lib/whale-first-pending
    systemctl daemon-reload
    udevadm control --reload
    rm -f "$state/getty" "$state/owner"
    rmdir "$state"
}

if [[ ${1:-} == x11 ]]; then
    [[ -f $state/owner && $(cat "$state/owner") == "$account" ]] || {
        echo "No hay instalación nativa gestionada para $account" >&2; exit 1;
    }
    rollback
    exit 0
fi
[[ ${1:-} == eglfs && ${2:-} =~ ^(yes|no)$ ]] || exit 2
auto=$2
[[ $(systemctl get-default) == graphical.target ]] || { echo "Se requiere graphical.target"; exit 1; }
systemctl is-enabled --quiet lightdm.service
systemctl is-active --quiet lightdm.service
[[ $(getent passwd "$account" | cut -d: -f7) == /bin/bash ]] || { echo "Se requiere Bash"; exit 1; }
for file in "${files[@]}" "$state" /var/lib/whale-first-pending; do
    if [[ -e $file || -L $file ]]; then echo "Ya existe $file. No se sobrescribe."; exit 1; fi
done
getty=$(systemctl is-enabled getty@tty3.service || :)
[[ $getty == enabled || $getty == disabled ]] || exit 1
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{getty,first,profile,sudoers,override}; rmdir "$tmp"' EXIT
sed -e "s/@USER@/$account/g" -e "s/@AUTO@/$auto/g" whale-getty.sh > "$tmp/getty"
sed "s/@USER@/$account/g" whale-first-check.sh > "$tmp/first"
sed "s/@USER@/$account/g" whale-profile.sh > "$tmp/profile"
cat > "$tmp/sudoers" <<EOF
$account ALL=(root) NOPASSWD: /usr/bin/kbd_mode -f -u -C /dev/tty3
$account ALL=(root) NOPASSWD: /usr/bin/systemctl --no-ask-password start lightdm.service
EOF
printf '[Service]\nExecStart=\nExecStart=-/usr/local/sbin/whale-getty\n' > "$tmp/override"
visudo -cf "$tmp/sudoers"
udevadm verify 71-whale-rii.rules
mkdir -m 700 "$state"
echo "$getty" > "$state/getty"
echo "$account" > "$state/owner"
trap 'trap - ERR; rollback; exit 1' ERR
install -m 755 "$tmp/getty" "${files[0]}"
install -m 755 "$tmp/first" "${files[1]}"
install -m 644 "$tmp/profile" "${files[2]}"
install -m 440 "$tmp/sudoers" "${files[3]}"
visudo -c
install -m 644 71-whale-rii.rules "${files[4]}"
install -D -m 644 "$tmp/override" "${files[5]}"
install -m 644 systemd/whale-first.{service,timer} "$system/"
systemctl daemon-reload
systemd-analyze verify getty@tty3.service whale-first.service whale-first.timer
systemctl enable getty@tty3.service
if [[ $auto == yes ]]; then
    touch /var/lib/whale-first-pending
    systemctl enable whale-first.timer
fi
systemctl set-default multi-user.target
