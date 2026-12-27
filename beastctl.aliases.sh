# beastctl shell aliases + functions
# Source this from your ~/.zshrc or ~/.bashrc:
#
#   source ~/beastctl/beastctl.aliases.sh
#
# All commands run with sudo because /dev/hidraw access still requires root
# until the udev rule is fully effective. If you verify the udev rule works
# (stat /dev/hidraw* shows 0666 for the ASUS devices), strip the sudo out.

BEASTCTL_HOME="$(cd "$(dirname "${BASH_SOURCE[0]:-${(%):-%x}}")" && pwd)"
export BEASTCTL_KBD="$BEASTCTL_HOME/src/beastctl_kbd_v6.py"
export BEASTCTL_ANIME="$BEASTCTL_HOME/src/beastctl_anime.py"
export BEASTCTL_FX="$BEASTCTL_HOME/src/beastctl_kbd_effects.py"
export BEASTCTL_PY="python3"

# ===================================================================
# Backlight master brightness (required for any RGB to show)
# ===================================================================
alias lights-on='echo 3 | sudo tee /sys/class/leds/asus::kbd_backlight/brightness > /dev/null'
alias lights-dim='echo 1 | sudo tee /sys/class/leds/asus::kbd_backlight/brightness > /dev/null'
alias lights-off='echo 0 | sudo tee /sys/class/leds/asus::kbd_backlight/brightness > /dev/null'

# ===================================================================
# Keyboard / logo / seat RGB (zone mode)
# ===================================================================
alias kbd-off='sudo $BEASTCTL_PY $BEASTCTL_KBD --off'
alias kbd-red='sudo $BEASTCTL_PY $BEASTCTL_KBD --red'
alias kbd-green='sudo $BEASTCTL_PY $BEASTCTL_KBD --green'
alias kbd-blue='sudo $BEASTCTL_PY $BEASTCTL_KBD --blue'
alias kbd-white='sudo $BEASTCTL_PY $BEASTCTL_KBD --white'
alias kbd-rainbow='sudo $BEASTCTL_PY $BEASTCTL_KBD --rainbow'

# Custom hex color: kbd-color FF8800
kbd-color() {
    if [ -z "$1" ]; then
        echo "Usage: kbd-color RRGGBB (e.g. kbd-color FF8800)"
        return 1
    fi
    sudo $BEASTCTL_PY $BEASTCTL_KBD --color "$1"
}

# Breathing effect: kbd-breathe FF0080
kbd-breathe() {
    if [ -z "$1" ]; then
        echo "Usage: kbd-breathe RRGGBB (e.g. kbd-breathe FF0080)"
        return 1
    fi
    sudo $BEASTCTL_PY $BEASTCTL_KBD --breathing "$1"
}

# Per-key test (W/A/S/D red, rest off)
alias kbd-wasd='sudo $BEASTCTL_PY $BEASTCTL_KBD --wasd-test'

# Per-key free-form: kbd-perkey 'w,a,s,d:FF0000;esc:00FF00'
kbd-perkey() {
    if [ -z "$1" ]; then
        echo "Usage: kbd-perkey 'SPEC' (e.g. 'w,a,s,d:FF0000;esc:00FF00')"
        return 1
    fi
    sudo $BEASTCTL_PY $BEASTCTL_KBD --per-key "$1"
}

# ===================================================================
# Keyboard-only (night mode): keyboard lit, seat/logo/lightbar DARK.
# Works by blanking zone mode first (kills seat/logo/lightbar), then
# using per-key mode which only touches rows 0-10 (keyboard keys).
# Numpad Enter stays dark in this mode (no per-key address found).
# Use kbd-red etc if you want everything including seat lit.
# ===================================================================
kbd-only() {
    local color="${1:-FF0000}"
    sudo $BEASTCTL_PY $BEASTCTL_KBD --off
    sleep 0.3
    sudo $BEASTCTL_PY $BEASTCTL_KBD --all-keys "$color"
}
alias kbd-only-red='kbd-only FF0000'
alias kbd-only-white='kbd-only FFFFFF'
alias kbd-only-blue='kbd-only 0000FF'
alias kbd-only-green='kbd-only 00FF00'
alias kbd-only-off='sudo $BEASTCTL_PY $BEASTCTL_KBD --off'

# ===================================================================
# Night-mode animations (streaming per-key, logo/seat/lightbar stay dark)
# ===================================================================
# These run detached in the background like anime-ripple. Kill with
# kbd-fx-stop (or beast-off for a full kill of everything).

kbd-only-breathe() {
    local color="${1:-FF0000}"
    pkill -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.3
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_FX --breathe "$color" \
        > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    disown 2>/dev/null
    echo "kbd-only-breathe: pulsing #$color, seat/logo/lightbar stay dark. Stop with kbd-fx-stop."
}

kbd-only-rainbow() {
    pkill -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.3
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_FX --rainbow \
        > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    disown 2>/dev/null
    echo "kbd-only-rainbow: cycling hues, seat/logo/lightbar stay dark. Stop with kbd-fx-stop."
}

kbd-only-mood() {
    pkill -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.3
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_FX --mood \
        > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    disown 2>/dev/null
    echo "kbd-only-mood: slow warm drift, seat/logo/lightbar stay dark. Stop with kbd-fx-stop."
}

# Per-key color-spread animations (different hues across keys, not one-color-at-a-time)
kbd-only-wave() {
    pkill -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.3
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_FX --wave \
        > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    disown 2>/dev/null
    echo "kbd-only-wave: horizontal rainbow sweep, seat/logo/lightbar stay dark. Stop with kbd-fx-stop."
}

kbd-only-diag() {
    pkill -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.3
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_FX --diag \
        > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    disown 2>/dev/null
    echo "kbd-only-diag: diagonal rainbow wave, seat/logo/lightbar stay dark. Stop with kbd-fx-stop."
}

kbd-only-ripple() {
    pkill -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.3
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_FX --ripple-hue \
        > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    disown 2>/dev/null
    echo "kbd-only-ripple: radial rainbow rings, seat/logo/lightbar stay dark. Stop with kbd-fx-stop."
}

# Helper for bg-launching an effect with optional period override
# Usage: _kbd_fx_bg <flag> [period_seconds] [label]
_kbd_fx_bg() {
    local flag="$1"
    local period="$2"
    local label="$3"
    pkill -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.3
    mkdir -p "$HOME/.cache"
    if [ -n "$period" ]; then
        nohup sudo $BEASTCTL_PY $BEASTCTL_FX $flag --period "$period" \
            > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    else
        nohup sudo $BEASTCTL_PY $BEASTCTL_FX $flag \
            > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    fi
    disown 2>/dev/null
    echo "$label (seat/logo/lightbar stay dark). Stop with kbd-fx-stop."
}

# Bouncing wave (Windows-style bounce). Optional speed arg: kbd-only-bounce 2 (fast)
kbd-only-bounce()    { _kbd_fx_bg "--bounce"    "$1" "kbd-only-bounce: color wave bouncing L→R→L"; }

# Surprise effects
kbd-only-fire()      { _kbd_fx_bg "--fire"      ""   "kbd-only-fire: flickering flames, hot bottom / cool top"; }
kbd-only-matrix()    { _kbd_fx_bg "--matrix"    ""   "kbd-only-matrix: green rain falling down the keyboard"; }
kbd-only-starfield() { _kbd_fx_bg "--starfield" ""   "kbd-only-starfield: quiet random twinkles on dark"; }
kbd-only-psyche()    { _kbd_fx_bg "--psyche"    "$1" "kbd-only-psyche: psychedelic per-key rainbow chaos"; }

# Heartbeat: optional color (default red). Usage: kbd-only-heartbeat FF00FF
kbd-only-heartbeat() {
    local color="${1:-FF0000}"
    pkill -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.3
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_FX --heartbeat "$color" \
        > "$HOME/.cache/beastctl-fx.log" 2>&1 &
    disown 2>/dev/null
    echo "kbd-only-heartbeat: double-pulse in #$color (seat/logo/lightbar stay dark). Stop with kbd-fx-stop."
}

kbd-fx-stop() {
    sudo pkill -TERM -f beastctl_kbd_effects.py 2>/dev/null
    sleep 0.4
    echo "kbd-fx-stop: effects stopped, keyboard blanked."
}

# ===================================================================
# AniMe Vision lid matrix
# ===================================================================
# Animations run as a DETACHED sudo process (root-owned, streaming frames
# continuously -- the AniMe has no frame buffer). Because they're launched
# with sudo, killing them REQUIRES sudo: a plain `pkill` silently fails on
# the root-owned process and the loop keeps repainting (that's what caused the
# stacked-ripple junk). Everything below uses `sudo pkill` + kills-before-
# launch so streams can never pile up. (mirrors the working kbd-fx pattern.)

# Kill EVERY anime stream (incl. root-owned) + blank the matrix. The EC holds
# the last frame until it gets a new one, so we send a dark frame after.
anime-stop() {
    sudo pkill -f beastctl_anime.py 2>/dev/null
    sleep 0.3
    sudo $BEASTCTL_PY $BEASTCTL_ANIME --off
    echo "anime-stop: matrix blanked, all streams killed."
}
# anime-off now does the robust thing (kill any stream, THEN blank) so it
# "just works" even when an animation is running.
alias anime-off='anime-stop'

# Solid fill (one-shot; kill any stream first so it sticks). Usage: anime-fill [0-255]
anime-fill() {
    sudo pkill -f beastctl_anime.py 2>/dev/null
    sleep 0.3
    sudo $BEASTCTL_PY $BEASTCTL_ANIME --fill "${1:-128}"
}

# Helper: kill any running stream, then launch a fresh detached one.
# Usage: _anime_bg <flag> <label>
_anime_bg() {
    local flag="$1" label="$2"
    sudo pkill -f beastctl_anime.py 2>/dev/null
    sleep 0.4   # let pkill land + release /dev/hidraw1 before the new proc grabs it
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_ANIME "$flag" \
        > "$HOME/.cache/beastctl-anime.log" 2>&1 &
    disown 2>/dev/null
    echo "$label  (detached; stop with anime-off / anime-stop)"
}

# Animations -- detached + self-cleaning (each launch kills the prior stream,
# so running anime twice can't stack two loops).
anime-ripple()   { _anime_bg --ripple   "anime-ripple"; }   # the default
anime()          { anime-ripple; }
anime-plasma()   { _anime_bg --plasma   "anime-plasma"; }
anime-sparkles() { _anime_bg --sparkles "anime-sparkles"; }
anime-wave()     { _anime_bg --wave     "anime-wave"; }
anime-gradient() { _anime_bg --gradient "anime-gradient"; }

# Factory STRIX default only returns on a cold reboot; this just blanks.
alias anime-strix='anime-stop; echo "note: factory STRIX only shows on cold boot; anime-off just blanks"'

# Text render on the lid: anime-text HERMES
anime-text() {
    if [ -z "$1" ]; then
        echo "Usage: anime-text STRING (e.g. anime-text BEAST)"
        return 1
    fi
    sudo pkill -f beastctl_anime.py 2>/dev/null
    sleep 0.3
    sudo $BEASTCTL_PY $BEASTCTL_ANIME --text "$1"
}

# Preview text in terminal without touching the lid
anime-preview() {
    if [ -z "$1" ]; then
        echo "Usage: anime-preview STRING"
        return 1
    fi
    $BEASTCTL_PY $BEASTCTL_ANIME --preview "$1"
}

# ===================================================================
# Power mode / platform profile (Silent / Balanced / Turbo equivalents)
# ===================================================================
# Writes to /sys/firmware/acpi/platform_profile. Same sysfs node asusctl
# writes to. Switches the ASUS EC fan curve + power limits in one shot.
# Fan curves are exposed separately at /sys/class/hwmon/hwmon*/pwm*_auto_*
# and auto-switch when the profile changes.
#
#   mode-quiet       : zero-RPM idle, lazy ramp. Silent but CPU throttles under sustained load.
#   mode-balanced    : daily default. Fans quiet at idle, ramp earlier than quiet.
#   mode-performance : turbo. Fans ramp aggressively. Use for benchmarks / inference / builds.
#   mode             : show current profile.
alias mode-quiet='echo quiet | sudo tee /sys/firmware/acpi/platform_profile >/dev/null && echo "mode: quiet"'
alias mode-balanced='echo balanced | sudo tee /sys/firmware/acpi/platform_profile >/dev/null && echo "mode: balanced"'
alias mode-performance='echo performance | sudo tee /sys/firmware/acpi/platform_profile >/dev/null && echo "mode: performance"'
alias mode='cat /sys/firmware/acpi/platform_profile'

# ===================================================================
# Convenience combos
# ===================================================================

# Turn everything on: backlight, red keyboard, ripple running detached in bg.
# The ripple is a continuous streaming animation (AniMe has no frame buffer,
# each frame must be streamed). We nohup + disown it so your shell prompt
# returns, Ctrl+C doesn't affect it, and the process stays alive until you
# explicitly stop it with `beast-off` or `anime-stop`.
beast-on() {
    # Platform profile to balanced: anti-overheat, sane fan curve.
    # Matches what beast-boot.sh does at boot so manual + systemd paths
    # behave identically.
    echo balanced | sudo tee /sys/firmware/acpi/platform_profile >/dev/null
    lights-on
    sudo $BEASTCTL_PY $BEASTCTL_KBD --red
    # Kill any previous anime stream before starting a new one. Must be sudo --
    # the stream is root-owned, a plain pkill can't touch it and they'd stack.
    # sleep 0.5 gives pkill time to land before we spawn the replacement,
    # otherwise the new process can race the old one on /dev/hidraw1.
    sudo pkill -f beastctl_anime.py 2>/dev/null
    sleep 0.5
    # Log to $HOME/.cache so the user's shell can create it without sudo.
    # (The boot script uses /var/log/ since it runs as root; different runners,
    # different log paths, no permission conflicts.)
    mkdir -p "$HOME/.cache"
    nohup sudo $BEASTCTL_PY $BEASTCTL_ANIME --ripple \
        > "$HOME/.cache/beastctl-anime.log" 2>&1 &
    disown 2>/dev/null
    echo "beast-on: mode=balanced, lights on, keyboard red, anime ripple running."
    echo "          stop RGB/anime: 'beast-off' or 'anime-stop'."
    echo "          beast-off does NOT change mode. Use mode-quiet/mode-performance to change."
}

beast-off() {
    sudo pkill -f beastctl_anime.py 2>/dev/null
    sudo $BEASTCTL_PY $BEASTCTL_KBD --off
    echo 0 | sudo tee /sys/class/leds/asus::kbd_backlight/brightness > /dev/null
    echo "beast-off: everything down."
}
