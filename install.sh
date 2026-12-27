#!/bin/bash
# Install the beastctl control room for the current user.
#
#   ./install.sh                     this computer only: http://localhost:7107
#   ./install.sh --tailnet           also reachable from your Tailscale devices
#   ./install.sh --react             let key presses light the keys. Reads the keyboard,
#                                    only to turn presses into light
#   ./install.sh --boot              also set fan profile and keyboard color at boot (root)
#   ./install.sh --remove            undo all of it. Your saved designs stay.
#
# Asks for sudo only for the udev rule and for --boot.
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
FLAGS="" BOOT="" REMOVE="" KEYBOARD=0200
SUDO="${SUDO:-sudo}"
RULE=/etc/udev/rules.d/70-beastctl.rules
for a in "$@"; do case "$a" in
    --tailnet|--force-lid|--keyboard=*) FLAGS+=" $a" ;;
    --react) FLAGS+=" $a"; KEYBOARD=0600 ;;
    --boot) BOOT=1 ;;
    --remove) REMOVE=1 ;;
    *) sed -n '2,12p' "$0"; exit 1 ;;
esac; done
[ "$(id -u)" -ne 0 ] || { echo "Run this as yourself, not as root."; exit 1; }

if [ -n "$REMOVE" ]; then
    systemctl --user disable --now beastctl.service 2>/dev/null || true
    rm -f "$UNITS/beastctl.service"
    systemctl --user daemon-reload
    [ -e "$RULE" ] && $SUDO sh -c "rm -f '$RULE'; udevadm control --reload; udevadm trigger --subsystem-match=hidraw"
    if [ -e /etc/systemd/system/beastctl-boot.service ]; then
        $SUDO sh -c "systemctl disable beastctl-boot.service; rm -rf /etc/systemd/system/beastctl-boot.service /usr/local/lib/beastctl; systemctl daemon-reload"
    fi
    echo "Removed. Saved designs are still in ${XDG_DATA_HOME:-$HOME/.local/share}/beastctl"
    exit 0
fi

python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Needs Python 3.9 or newer."; exit 1; }

# The udev rule. Needed if we can't open a controller, if key press effects were
# switched on or off, or if the rule from before 1.0 is there: that one let every
# user on the machine read the keyboard.
OLD=/etc/udev/rules.d/99-beastctl.rules
need_rule="" found=""
for d in /sys/class/hidraw/*; do
    [ -e "$d/device/uevent" ] || continue
    if grep -qE '0B05:0000(19B6|193B)' "$d/device/uevent"; then
        found=1
        [ -w "/dev/$(basename "$d")" ] || need_rule=1
    fi
done
[ -n "$found" ] || echo "No ASUS light controllers here. The simulator will still work."
wanted="$(mktemp)"
trap 'rm -f "$wanted"' EXIT
chmod 644 "$wanted"
sed -e "s|@USER@|$USER|" -e "s|@KEYBOARD@|$KEYBOARD|" "$ROOT/70-beastctl.rules" | grep -v '^#' > "$wanted"
[ -e "$OLD" ] && need_rule=1
if [ -e "$RULE" ] || [ "$KEYBOARD" = 0600 ]; then
    cmp -s "$wanted" "$RULE" || need_rule=1
fi
if [ -n "$found" ] && [ -n "$need_rule" ]; then
    echo "Setting who may use the light controllers (needs root once):"
    $SUDO sh -c "install -m 644 '$wanted' '$RULE' && rm -f '$OLD' && udevadm control --reload && udevadm trigger --subsystem-match=hidraw && udevadm settle"
fi

mkdir -p "$UNITS"
# Folder names can hold spaces, and % & | \ mean something to systemd or sed.
safe="$(printf '%s' "$ROOT" | sed -e 's/%/%%/g' -e 's/[&|\\]/\\&/g')"
sed -e "s|@ROOT@|$safe|" -e "s| @FLAGS@|$FLAGS|" "$ROOT/systemd/beastctl.service" > "$UNITS/beastctl.service"
systemctl --user daemon-reload
systemctl --user enable beastctl.service 2>/dev/null
systemctl --user restart beastctl.service

if [ -n "$BOOT" ]; then
    # Root must not run files that this user can edit, so it gets its own copy.
    LIB=/usr/local/lib/beastctl
    sed "s|@USER@|$USER|" "$ROOT/systemd/beastctl-boot.service" > "$wanted"
    $SUDO sh -c "install -d -o root -g root '$LIB' '$LIB/scripts' '$LIB/src' \
        && install -o root -g root -m 755 '$ROOT/scripts/beast-boot.sh' '$LIB/scripts/' \
        && install -o root -g root -m 644 '$ROOT/src/beastctl_kbd_v6.py' '$ROOT/src/beastctl_anime.py' '$LIB/src/' \
        && install -m 644 '$wanted' /etc/systemd/system/beastctl-boot.service \
        && systemctl daemon-reload && systemctl enable beastctl-boot.service"
elif grep -qs "ExecStart=$HOME" /etc/systemd/system/beastctl-boot.service; then
    echo "Your boot setup runs as root from your home folder. Run ./install.sh with --boot added to move it somewhere safe."
fi

answers() { python3 -c 'import urllib.request as u; u.urlopen("http://127.0.0.1:7107/api/state", timeout=2)' 2>/dev/null; }
for _ in $(seq 1 20); do answers && break; sleep 0.5; done
answers || { echo "It did not start:"; journalctl --user -u beastctl -n 15 --no-pager; exit 1; }
echo "beastctl is running: http://localhost:7107"
if [[ "$FLAGS" == *--tailnet* ]]; then
    echo "On your tailnet:     http://$(hostname | tr '[:upper:]' '[:lower:]'):7107   (no login, any device on it can drive the lights)"
fi
