#!/usr/bin/env python3
"""
beastctl kbd effects, streaming per-key animations for night mode.

Keeps logo/seat/lightbar DARK (zone black commit once at startup, then pure
per-key frames that never touch row 11). AniMe Vision is on a different
device path, so it stays untouched whether or not the lid animation is on.

Effects:
  --breathe RRGGBB    Pulse brightness on a single color (default: red)
  --rainbow           Cycle hue continuously, whole keyboard one color at a time
  --mood              Slow warm color drift (amber/pink/purple/deep blue)

SIGTERM exits cleanly: blanks keyboard (via zone mode black) so the last
frame doesn't stick.
"""
import sys
import os
import time
import math
import signal
import argparse
import colorsys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from beastctl_kbd_v6 import Keyboard


def build_frame(r, g, b):
    """Build the 11 per-key packets with color (r,g,b) at every valid position."""
    packets = []
    for n in range(11):
        pkt = bytearray(64)
        pkt[0] = 0x5D
        pkt[1] = 0xBC
        pkt[2] = 0x00
        pkt[3] = 0x01
        pkt[4] = 0x01
        pkt[5] = 0x01
        pkt[6] = (n << 4) & 0xFF
        pkt[7] = 0x08 if n == 10 else 0x10
        pkt[8] = 0x00
        for col in range(9, 61, 3):
            pkt[col] = r
            pkt[col + 1] = g
            pkt[col + 2] = b
        packets.append(pkt)
    return packets


# Col index 0-17 for each of the 18 valid col byte offsets (9, 12, ..., 60)
COL_INDICES = list(range(18))


def build_frame_mapped(color_fn):
    """Build 11 per-key packets where color_fn(row, col_idx) -> (r,g,b)."""
    packets = []
    for n in range(11):
        pkt = bytearray(64)
        pkt[0] = 0x5D
        pkt[1] = 0xBC
        pkt[2] = 0x00
        pkt[3] = 0x01
        pkt[4] = 0x01
        pkt[5] = 0x01
        pkt[6] = (n << 4) & 0xFF
        pkt[7] = 0x08 if n == 10 else 0x10
        pkt[8] = 0x00
        for ci in COL_INDICES:
            byte_col = 9 + ci * 3
            r, g, b = color_fn(n, ci)
            pkt[byte_col] = r
            pkt[byte_col + 1] = g
            pkt[byte_col + 2] = b
        packets.append(pkt)
    return packets


def send_frame(kbd, packets):
    for pkt in packets:
        kbd.write_output(bytes(pkt))
        time.sleep(0.005)


def startup(kbd):
    """Handshake, zone-black (kills logo/seat/lightbar), switch to per-key."""
    kbd.init_handshake()
    kbd.set_zone_color(0, 0, 0)
    kbd.apply()
    time.sleep(0.3)
    kbd.per_key_init()
    time.sleep(0.05)


def shutdown(kbd):
    """Blank keyboard via zone mode so the last per-key frame doesn't stick."""
    try:
        kbd.set_zone_color(0, 0, 0)
        kbd.apply()
    except Exception:
        pass


def install_sigterm(kbd):
    def handler(signum, frame):
        shutdown(kbd)
        sys.exit(0)
    signal.signal(signal.SIGTERM, handler)
    signal.signal(signal.SIGINT, handler)


def hex_to_rgb(s):
    s = s.strip().lstrip('#')
    if len(s) != 6:
        raise ValueError(f"Invalid hex: {s}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def breathe(kbd, hex_color, period_s=3.0, fps=20):
    r0, g0, b0 = hex_to_rgb(hex_color)
    frame_dt = 1.0 / fps
    t = 0.0
    while True:
        # Sine from 0.05 to 1.0 so it never fully blacks (keeps night-mode ambient)
        phase = (math.sin(2 * math.pi * t / period_s) + 1) / 2
        scale = 0.05 + 0.95 * phase
        r = int(r0 * scale)
        g = int(g0 * scale)
        b = int(b0 * scale)
        send_frame(kbd, build_frame(r, g, b))
        t += frame_dt
        # Packet send already eats ~55ms; sleep the remainder if any
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def rainbow(kbd, period_s=10.0, fps=20):
    frame_dt = 1.0 / fps
    t = 0.0
    while True:
        h = (t / period_s) % 1.0
        r, g, b = colorsys.hsv_to_rgb(h, 1.0, 1.0)
        send_frame(kbd, build_frame(int(r * 255), int(g * 255), int(b * 255)))
        t += frame_dt
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def wave(kbd, period_s=6.0, fps=20):
    """Horizontal rainbow: each col is a different hue, whole thing shifts over time.
    Rows all share the same hue per col, which gives a clean left-to-right color spread."""
    frame_dt = 1.0 / fps
    t = 0.0
    # 18 cols, so hue advances 1/18 per col
    while True:
        offset = (t / period_s) % 1.0
        def color_fn(row, ci):
            h = (ci / 18.0 + offset) % 1.0
            r, g, b = colorsys.hsv_to_rgb(h, 1.0, 1.0)
            return int(r * 255), int(g * 255), int(b * 255)
        send_frame(kbd, build_frame_mapped(color_fn))
        t += frame_dt
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def diag(kbd, period_s=8.0, fps=20):
    """Diagonal rainbow wave: hue depends on row + col, shifts over time.
    Creates a diagonal color sweep that moves across the keyboard."""
    frame_dt = 1.0 / fps
    t = 0.0
    while True:
        offset = (t / period_s) % 1.0
        def color_fn(row, ci):
            # Normalize row (0-10) and ci (0-17) and combine for diagonal effect
            h = ((row / 11.0) * 0.4 + (ci / 18.0) * 0.6 + offset) % 1.0
            r, g, b = colorsys.hsv_to_rgb(h, 1.0, 1.0)
            return int(r * 255), int(g * 255), int(b * 255)
        send_frame(kbd, build_frame_mapped(color_fn))
        t += frame_dt
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def bounce(kbd, period_s=4.0, fps=25, base_hue=None):
    """Horizontal wave that sweeps left-to-right then right-to-left.
    A bright color peak travels across cols; keys near the peak are bright,
    keys far from the peak are dim. Hue slowly cycles over time as well."""
    frame_dt = 1.0 / fps
    t = 0.0
    import random
    while True:
        # Triangle wave: peak goes 0 -> 1 -> 0 over period_s
        phase = (t / period_s) % 1.0
        peak = 1.0 - abs(1.0 - 2.0 * phase)
        peak_col = peak * 17.0  # 18 cols, 0-17
        # Slowly cycle the base hue
        hue = base_hue if base_hue is not None else (t / (period_s * 3)) % 1.0
        def color_fn(row, ci):
            # Distance from the peak col, 0 = on peak, 17 = far edge
            d = abs(ci - peak_col)
            # Brightness falloff: on-peak bright, far-side dim
            brightness = max(0.08, 1.0 - (d / 6.0))
            r, g, b = colorsys.hsv_to_rgb(hue, 1.0, brightness)
            return int(r * 255), int(g * 255), int(b * 255)
        send_frame(kbd, build_frame_mapped(color_fn))
        t += frame_dt
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def fire(kbd, period_s=0.1, fps=18):
    """Flickering fire: bottom rows hot (red/orange/yellow), top rows cool,
    random flicker per frame makes it feel alive. No time-period smoothness,
    this is meant to look chaotic and warm."""
    import random
    frame_dt = 1.0 / fps
    while True:
        flicker_seed = random.random()
        def color_fn(row, ci):
            # Bottom rows (high n) hotter, top rows cooler
            row_heat = row / 10.0  # 0 top -> 1 bottom
            # Per-key flicker variance
            flicker = random.uniform(0.6, 1.0)
            # Hue: 0.0 red at hot, 0.15 yellow at cool top
            hue = 0.02 + (1.0 - row_heat) * 0.12
            # Saturation high, value higher at bottom
            value = (0.25 + 0.75 * row_heat) * flicker
            sat = 1.0
            r, g, b = colorsys.hsv_to_rgb(hue, sat, value)
            return int(r * 255), int(g * 255), int(b * 255)
        send_frame(kbd, build_frame_mapped(color_fn))
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def matrix(kbd, period_s=0.1, fps=15, trail_length=4, spawn_rate=0.25):
    """Matrix rain: green drops falling down columns with trailing fade.
    Each col has its own drops; new drops spawn randomly at row 0."""
    import random
    frame_dt = 1.0 / fps
    # drops[col_idx] = list of row positions (floats, row count)
    drops = {ci: [] for ci in range(18)}
    while True:
        # Maybe spawn a new drop per col
        for ci in range(18):
            if random.random() < spawn_rate:
                drops[ci].append(0.0)
        # Advance all drops
        for ci in range(18):
            drops[ci] = [d + 1.0 for d in drops[ci] if d < 11 + trail_length]

        # Build brightness grid
        grid = [[0.0 for _ in range(18)] for _ in range(11)]
        for ci, drop_list in drops.items():
            for d in drop_list:
                head_row = int(d)
                for i in range(trail_length):
                    row = head_row - i
                    if 0 <= row < 11:
                        # Head is brightest, tail fades
                        brightness = 1.0 - (i / trail_length)
                        grid[row][ci] = max(grid[row][ci], brightness)

        def color_fn(row, ci):
            b = grid[row][ci]
            if b <= 0.0:
                return 0, 0, 0
            # Head (brightest) is near-white-green, tail is deep green
            if b > 0.85:
                return int(180 * b), 255, int(180 * b)
            return 0, int(255 * b), int(40 * b)
        send_frame(kbd, build_frame_mapped(color_fn))
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def starfield(kbd, period_s=0.15, fps=15, spawn_rate=0.12, fade=0.85):
    """Quiet starfield: dark keyboard with random bright pinpoints that
    twinkle in and fade out. Calm and subtle."""
    import random
    frame_dt = 1.0 / fps
    grid = [[0.0 for _ in range(18)] for _ in range(11)]
    while True:
        # Spawn new stars randomly
        for _ in range(3):
            if random.random() < spawn_rate:
                r = random.randint(0, 10)
                c = random.randint(0, 17)
                grid[r][c] = 1.0
        # Fade all stars
        for r in range(11):
            for c in range(18):
                grid[r][c] *= fade

        def color_fn(row, ci):
            b = grid[row][ci]
            if b <= 0.02:
                return 0, 0, 0
            # Cool white-blue stars
            return int(200 * b), int(220 * b), int(255 * b)
        send_frame(kbd, build_frame_mapped(color_fn))
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def heartbeat(kbd, period_s=1.0, fps=25, hex_color="FF0000"):
    """Double-beat heart pulse on one color. Two quick peaks then a gap,
    like lub-dub lub-dub."""
    r0, g0, b0 = hex_to_rgb(hex_color)
    frame_dt = 1.0 / fps
    t = 0.0
    while True:
        # Phase in [0, 1)
        phase = (t / period_s) % 1.0
        # Two gaussian-like peaks at 0.1 and 0.25, rest dim
        def peak(p, center, width):
            return math.exp(-((p - center) ** 2) / (2 * width ** 2))
        intensity = max(
            peak(phase, 0.05, 0.03),
            peak(phase, 0.20, 0.04) * 0.8,
        )
        intensity = max(0.08, intensity)
        r = int(r0 * intensity)
        g = int(g0 * intensity)
        b = int(b0 * intensity)
        send_frame(kbd, build_frame(r, g, b))
        t += frame_dt
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def psyche(kbd, period_s=2.0, fps=25):
    """Psychedelic: each key's hue cycles at a slightly different rate,
    creating chaotic shimmering rainbow soup. Crazy stuff."""
    frame_dt = 1.0 / fps
    t = 0.0
    while True:
        def color_fn(row, ci):
            # Each key has a unique phase derived from position
            phase_offset = (row * 0.13 + ci * 0.07) % 1.0
            h = (t / period_s + phase_offset) % 1.0
            # Slight saturation variance too
            sat = 0.85 + 0.15 * math.sin(t * 2 + row + ci)
            r, g, b = colorsys.hsv_to_rgb(h, sat, 1.0)
            return int(r * 255), int(g * 255), int(b * 255)
        send_frame(kbd, build_frame_mapped(color_fn))
        t += frame_dt
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def ripple_hue(kbd, period_s=5.0, fps=20):
    """Radial hue ripple from center, circular rainbow rings expanding outward."""
    frame_dt = 1.0 / fps
    t = 0.0
    cx, cy = 9.0, 5.0  # approx center of the 11x18 grid
    max_d = math.hypot(cx, cy)
    while True:
        offset = (t / period_s) % 1.0
        def color_fn(row, ci):
            d = math.hypot(ci - cx, row - cy) / max_d
            h = (d + offset) % 1.0
            r, g, b = colorsys.hsv_to_rgb(h, 1.0, 1.0)
            return int(r * 255), int(g * 255), int(b * 255)
        send_frame(kbd, build_frame_mapped(color_fn))
        t += frame_dt
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def mood(kbd, period_s=30.0, fps=15):
    """Slow drift through warm colors: amber -> pink -> purple -> deep blue -> amber."""
    frame_dt = 1.0 / fps
    # Waypoint hues (0-1): amber, pink, purple, deep blue
    waypoints = [0.10, 0.92, 0.75, 0.62]
    t = 0.0
    while True:
        phase = (t / period_s) % 1.0
        # Interpolate between waypoints
        segment_count = len(waypoints)
        segment_pos = phase * segment_count
        seg_i = int(segment_pos) % segment_count
        seg_frac = segment_pos - int(segment_pos)
        h0 = waypoints[seg_i]
        h1 = waypoints[(seg_i + 1) % segment_count]
        # Shortest-path hue interpolation
        diff = h1 - h0
        if diff > 0.5:
            diff -= 1.0
        elif diff < -0.5:
            diff += 1.0
        h = (h0 + diff * seg_frac) % 1.0
        r, g, b = colorsys.hsv_to_rgb(h, 0.85, 0.9)
        send_frame(kbd, build_frame(int(r * 255), int(g * 255), int(b * 255)))
        t += frame_dt
        remaining = frame_dt - 0.055
        if remaining > 0:
            time.sleep(remaining)


def main():
    p = argparse.ArgumentParser(description="beastctl keyboard effects (streaming)")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--breathe", type=str, metavar="RRGGBB",
                   help="Pulse brightness on a single color")
    g.add_argument("--rainbow", action="store_true",
                   help="Cycle hue continuously")
    g.add_argument("--mood", action="store_true",
                   help="Slow warm color drift (whole keyboard one color)")
    g.add_argument("--wave", action="store_true",
                   help="Horizontal rainbow: left-to-right hue spread shifting over time")
    g.add_argument("--diag", action="store_true",
                   help="Diagonal rainbow wave across the keyboard")
    g.add_argument("--ripple-hue", action="store_true",
                   help="Radial rainbow rings expanding from keyboard center")
    g.add_argument("--bounce", action="store_true",
                   help="Bouncing color wave: sweeps left to right then right to left")
    g.add_argument("--fire", action="store_true",
                   help="Flickering fire: hot bottom rows, cool top rows, random flicker")
    g.add_argument("--matrix", action="store_true",
                   help="Matrix rain: green drops falling down the keyboard")
    g.add_argument("--starfield", action="store_true",
                   help="Quiet starfield: random twinkling pinpoints on dark")
    g.add_argument("--heartbeat", type=str, metavar="RRGGBB", nargs="?", const="FF0000",
                   help="Double-beat heart pulse (default red). Pass hex for custom color.")
    g.add_argument("--psyche", action="store_true",
                   help="Psychedelic per-key rainbow chaos (crazy)")
    p.add_argument("--period", type=float, default=None,
                   help="Effect period in seconds (default: breathe=3, rainbow=10, mood=30)")
    p.add_argument("--fps", type=int, default=None,
                   help="Frames per second (default: 20 for breathe/rainbow, 15 for mood)")
    args = p.parse_args()

    kbd = Keyboard()
    kbd.open()
    install_sigterm(kbd)
    try:
        startup(kbd)
        if args.breathe:
            breathe(kbd, args.breathe,
                    period_s=args.period or 3.0,
                    fps=args.fps or 20)
        elif args.rainbow:
            rainbow(kbd,
                    period_s=args.period or 10.0,
                    fps=args.fps or 20)
        elif args.mood:
            mood(kbd,
                 period_s=args.period or 30.0,
                 fps=args.fps or 15)
        elif args.wave:
            wave(kbd,
                 period_s=args.period or 6.0,
                 fps=args.fps or 20)
        elif args.diag:
            diag(kbd,
                 period_s=args.period or 8.0,
                 fps=args.fps or 20)
        elif args.ripple_hue:
            ripple_hue(kbd,
                       period_s=args.period or 5.0,
                       fps=args.fps or 20)
        elif args.bounce:
            bounce(kbd,
                   period_s=args.period or 4.0,
                   fps=args.fps or 25)
        elif args.fire:
            fire(kbd, fps=args.fps or 18)
        elif args.matrix:
            matrix(kbd, fps=args.fps or 15)
        elif args.starfield:
            starfield(kbd, fps=args.fps or 15)
        elif args.heartbeat:
            heartbeat(kbd,
                      period_s=args.period or 1.0,
                      fps=args.fps or 25,
                      hex_color=args.heartbeat)
        elif args.psyche:
            psyche(kbd,
                   period_s=args.period or 2.0,
                   fps=args.fps or 25)
    finally:
        shutdown(kbd)
        kbd.close()


if __name__ == "__main__":
    main()
