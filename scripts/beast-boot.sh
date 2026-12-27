#!/bin/bash
# beast-boot.sh: put the laptop in a known state at boot. Optional, installed by
# "./install.sh --boot" and run once by beastctl-boot.service, as root.
#
#   1. fan profile = balanced (Windows can leave it somewhere else)
#   2. keyboard backlight = max
#   3. whole keyboard, eye and base = red (BEAST_COLOR=RRGGBB to change it)
#   4. lid ripple, only if the control room is not installed. If it is, the
#      control room brings back whatever you had on.
#
# Every step is guarded, one failing does not stop the others.

# It runs from a root-owned copy in /usr/local/lib/beastctl, never from your home
# folder, where any program of yours could change what root runs at boot.

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
log() { echo "[beast-boot] $*"; }

# USB can lag a few seconds behind this unit on a cold boot.
ready() { grep -qs "0B05.*19B6" /sys/class/hidraw/*/device/uevent; }
for _ in $(seq 1 25); do ready && break; sleep 0.2; done
ready || log "WARN: keyboard controller not found after 5s, continuing"

echo balanced > /sys/firmware/acpi/platform_profile 2>/dev/null && log "mode=balanced" || log "WARN: platform_profile not set"
echo 3 > "/sys/class/leds/asus::kbd_backlight/brightness" 2>/dev/null && log "backlight=3" || log "WARN: backlight not set"
python3 -I -B "$ROOT/src/beastctl_kbd_v6.py" --color "${BEAST_COLOR:-FF0000}" && log "color=${BEAST_COLOR:-FF0000}" || log "WARN: keyboard color not set"

owner_home="$(getent passwd "${BEAST_USER:-$(stat -c %U "$ROOT")}" | cut -d: -f6)"
if [ -e "$owner_home/.config/systemd/user/default.target.wants/beastctl.service" ]; then
    log "lid left to the control room"
    exit 0
fi
pkill -f beastctl_anime.py 2>/dev/null || true
sleep 0.5
setsid nohup python3 -I -B "$ROOT/src/beastctl_anime.py" --ripple > /var/log/beastctl-anime.log 2>&1 < /dev/null &
disown 2>/dev/null || true
log "lid=ripple"
exit 0
