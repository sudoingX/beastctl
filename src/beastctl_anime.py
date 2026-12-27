#!/usr/bin/env python3
"""
beastctl -- AniMe Vision controller for ASUS ROG SCAR 18 G835LX

Uses the G835L physical LED layout (810 LEDs in a staggered triangle + rectangle
arrangement on a 68x34 design canvas). Packing algorithm ported from asusctl
rog-anime/src/diagonal.rs.

Stdlib-only: uses /dev/hidraw ioctl, no hidapi dependency.

Protocol: SET_REPORT Feature Report, Report ID 0x5E, 640 bytes.
Device: ITE8295 EC (VID 0x0B05, PID 0x193B).
"""

import argparse
import fcntl
import math
import os
import signal
import sys
import time

VENDOR_ID = 0x0B05
PRODUCT_ID = 0x193B

# G835L AniMe Vision physical layout
#
# The matrix has 810 physical LEDs:
#   - Triangle section: rows 0-27, row length = row/2 + 1 (210 LEDs)
#   - Rectangle section: rows 28-67, constant 15 LEDs per row (600 LEDs)
#
# Design canvas: 68 (wide) x 34 (tall). Even rows start at even pixel X,
# odd rows start at odd pixel X (staggered by 1 pixel / half an LED pitch).
CANVAS_WIDTH = 68
CANVAS_HEIGHT = 34
G835L_ROWS = 68
G835L_LED_LEN = 810

# USB framing (matches asusctl rog-anime)
REPORT_SIZE = 640
BLOCK_START = 7              # 7-byte header per packet
PANE_LEN = 627               # 634 - 7, usable bytes per pane
USB_PREFIX1 = bytes([0x5E, 0xC0, 0x02, 0x01, 0x00, 0x73, 0x02])
USB_PREFIX2 = bytes([0x5E, 0xC0, 0x02, 0x74, 0x02, 0x73, 0x02])
COMMIT_PREFIX = bytes([0x5E, 0xC0, 0x03, 0x00, 0x00, 0x00, 0x00])


# =========================================================================
# G835L packing algorithm (ported from asusctl rog-anime/src/diagonal.rs)
# =========================================================================

def row_length(row):
    """Number of LEDs in a given row of the G835L matrix."""
    if row < 28:
        return row // 2 + 1
    return 15


def first_x(row):
    """Starting X (in LED units) for the first LED of a given row."""
    if row < 28:
        return 0
    return (row - 28) // 2


def pack_g835l(canvas):
    """Pack a 68x34 canvas (list of lists of brightness 0-255) into the 810-byte
    LED buffer using the G835L diagonal packing algorithm.
    """
    buf = bytearray(G835L_LED_LEN)
    buf_idx = 0

    for row in range(G835L_ROWS):
        length = row_length(row)
        img_y = row // 2
        base_x = first_x(row)
        stagger = row % 2

        for i in range(length):
            img_x = (base_x + i) * 2 + stagger
            if 0 <= img_y < CANVAS_HEIGHT and 0 <= img_x < CANVAS_WIDTH:
                val = canvas[img_y][img_x]
            else:
                val = 0
            if buf_idx < len(buf):
                buf[buf_idx] = val & 0xFF
            buf_idx += 1

    return bytes(buf)


# =========================================================================
# FrameBuffer -- the public drawing API
# =========================================================================

class FrameBuffer:
    """A 68x34 canvas you draw into. Pack to the 810-byte LED buffer with
    .to_led_buffer() and send via send_frame(fd, ...).

    Coordinates: (x=0, y=0) is top-left. (x=67, y=33) is bottom-right.
    Brightness: 0 (off) to 255 (max).
    """

    __slots__ = ("canvas",)

    def __init__(self):
        self.canvas = [[0] * CANVAS_WIDTH for _ in range(CANVAS_HEIGHT)]

    def set(self, x, y, brightness):
        if 0 <= x < CANVAS_WIDTH and 0 <= y < CANVAS_HEIGHT:
            self.canvas[y][x] = max(0, min(255, int(brightness)))

    def get(self, x, y):
        if 0 <= x < CANVAS_WIDTH and 0 <= y < CANVAS_HEIGHT:
            return self.canvas[y][x]
        return 0

    def fill(self, brightness):
        brightness = max(0, min(255, int(brightness)))
        for y in range(CANVAS_HEIGHT):
            row = self.canvas[y]
            for x in range(CANVAS_WIDTH):
                row[x] = brightness

    def clear(self):
        self.fill(0)

    def apply_scale(self, factor):
        """Scale every pixel's brightness by a float factor (0.0-1.0+).
        Useful for pulse effects. Clamps to [0, 255]."""
        for y in range(CANVAS_HEIGHT):
            row = self.canvas[y]
            for x in range(CANVAS_WIDTH):
                v = int(row[x] * factor)
                row[x] = 0 if v < 0 else (255 if v > 255 else v)

    def copy(self):
        new = FrameBuffer()
        for y in range(CANVAS_HEIGHT):
            new.canvas[y] = list(self.canvas[y])
        return new

    def to_led_buffer(self):
        return pack_g835l(self.canvas)


# =========================================================================
# Device I/O via stdlib hidraw
# =========================================================================

def find_ite_hidraw():
    """Find the hidraw device for the ITE8295 (0B05:193B)."""
    for name in sorted(os.listdir("/sys/class/hidraw")):
        try:
            with open(f"/sys/class/hidraw/{name}/device/uevent") as f:
                content = f.read()
            if "0B05" in content and "193B" in content:
                return f"/dev/{name}"
        except (OSError, IOError):
            continue
    return None


def hidiocsfeature(length):
    """HIDIOCSFEATURE(len) = _IOWR('H', 6, len). Matches v6 keyboard usage."""
    return (3 << 30) | (length << 16) | (0x48 << 8) | 0x06


def open_device():
    path = find_ite_hidraw()
    if not path:
        print("ERROR: ITE8295 hidraw device not found")
        print("  Expected device 0B05:193B")
        sys.exit(1)
    try:
        fd = os.open(path, os.O_RDWR)
    except OSError as e:
        print(f"ERROR: cannot open {path}: {e}")
        print("  Run with sudo or configure a udev rule")
        sys.exit(1)
    return fd


def send_feature_report(fd, data):
    buf = bytearray(data)
    fcntl.ioctl(fd, hidiocsfeature(len(buf)), buf)


def send_frame(fd, led_buffer):
    """Send a complete AniMe Vision frame.

    led_buffer: 810 bytes from FrameBuffer.to_led_buffer()

    Sends two 640-byte Feature Reports (page1 = first 627 bytes, page2 =
    remaining up to 627 bytes) plus a commit packet.
    """
    pane1 = bytearray(REPORT_SIZE)
    pane1[:7] = USB_PREFIX1
    pane1_data = led_buffer[:PANE_LEN]
    pane1[BLOCK_START:BLOCK_START + len(pane1_data)] = pane1_data

    pane2 = bytearray(REPORT_SIZE)
    pane2[:7] = USB_PREFIX2
    if len(led_buffer) > PANE_LEN:
        pane2_data = led_buffer[PANE_LEN:]
        pane2[BLOCK_START:BLOCK_START + len(pane2_data)] = pane2_data

    commit = bytearray(REPORT_SIZE)
    commit[:7] = COMMIT_PREFIX

    send_feature_report(fd, bytes(pane1))
    send_feature_report(fd, bytes(pane2))
    send_feature_report(fd, bytes(commit))


def physical_center_x(canvas_y):
    """The center x of the G835L physical LED area at a given canvas y.

    Triangle (y 0-13): width = 2*(y+1), left edge stays at x=0, right edge
    extends to x = 2*y+1. Center = y + 0.5.

    Rectangle (y 14-33): width = 30, left edge slides from x=0 to x=38,
    right edge from x=29 to x=67. Slope = 2 x per y.
    At y=14 center = 14.5. At y=33 center = 52.5.
    Formula: center = 2*y - 13.5 (matches 14.5 at y=14, 52.5 at y=33).
    """
    if canvas_y <= 13:
        return canvas_y  # actually y+0.5, truncate to y for int math
    return 2 * canvas_y - 14  # 2*y - 13.5, truncate down


def physical_width(canvas_y):
    """Width (in x pixels) of the physical LED area at a given canvas y."""
    if canvas_y <= 13:
        return 2 * (canvas_y + 1)
    return 30



# Hand-crafted thin caduceus.
# - Staff = 1-pixel wide column (col 6)
# - Wings = 1-pixel outline at the top (spreading from col 0/12 inward)
# - Serpent = 1 illusion, rolling around the staff as 5 circles
#   (each circle is 7 wide x 3 tall, with the staff visible through the middle)
# - 2-row gaps between each circle for breathing room
# 13 wide x 29 tall. Each row is exactly 13 characters.
CADUCEUS_THIN_ROWS = [
    "#           #",  # wing tips
    " #         # ",
    "  #       #  ",
    "   #######   ",  # wing base
    "      #      ",  # staff head
    "    #####    ",  # circle 1 top
    "   #  #  #   ",  # circle 1 mid (staff through middle)
    "    #####    ",  # circle 1 bottom
    "      #      ",  # gap 1
    "      #      ",
    "    #####    ",  # circle 2
    "   #  #  #   ",
    "    #####    ",
    "      #      ",  # gap 2
    "      #      ",
    "    #####    ",  # circle 3
    "   #  #  #   ",
    "    #####    ",
    "      #      ",  # gap 3
    "      #      ",
    "    #####    ",  # circle 4
    "   #  #  #   ",
    "    #####    ",
    "      #      ",  # gap 4
    "      #      ",
    "    #####    ",  # circle 5
    "   #  #  #   ",
    "    #####    ",
    "      #      ",  # tail
]


def draw_caduceus(fb, brightness=255, top_y=None):
    """Draw a thin 1-pixel-linework caduceus following the matrix diagonal.

    Each row of the art is placed at the physical center of the LED area for
    that canvas y, so the glyph tracks the parallelogram slope and fits
    inside the LED shape. Single-pixel lines give breathing room and read
    cleanly on the monochrome matrix.
    """
    bw = len(CADUCEUS_THIN_ROWS[0])
    bh = len(CADUCEUS_THIN_ROWS)

    if top_y is None:
        # Center vertically in the canvas
        top_y = max(0, (CANVAS_HEIGHT - bh) // 2)

    for by, row_str in enumerate(CADUCEUS_THIN_ROWS):
        canvas_y = top_y + by
        if canvas_y < 0 or canvas_y >= CANVAS_HEIGHT:
            continue
        center_x = physical_center_x(canvas_y)
        x_start = center_x - bw // 2
        for bx, ch in enumerate(row_str):
            if ch != ' ':
                fb.set(x_start + bx, canvas_y, brightness)


# =========================================================================
# 3x5 Pixel Font -- for short labels on the AniMe matrix
# =========================================================================
#
# Each letter is 3 columns wide x 5 rows tall. '#' = on, '.' = off.
# Characters are designed for tiny monochrome output and lean on negative
# space for legibility. Add more as needed.

FONT_3x5 = {
    "A": ["###", "#.#", "###", "#.#", "#.#"],
    "B": ["##.", "#.#", "##.", "#.#", "##."],
    "C": ["###", "#..", "#..", "#..", "###"],
    "D": ["##.", "#.#", "#.#", "#.#", "##."],
    "E": ["###", "#..", "##.", "#..", "###"],
    "F": ["###", "#..", "##.", "#..", "#.."],
    "G": ["###", "#..", "#.#", "#.#", "###"],
    "H": ["#.#", "#.#", "###", "#.#", "#.#"],
    "I": ["###", ".#.", ".#.", ".#.", "###"],
    "J": ["###", "..#", "..#", "#.#", "###"],
    "K": ["#.#", "##.", "#..", "##.", "#.#"],
    "L": ["#..", "#..", "#..", "#..", "###"],
    "M": ["#.#", "###", "###", "#.#", "#.#"],
    "N": ["#.#", "###", "###", "###", "#.#"],
    "O": ["###", "#.#", "#.#", "#.#", "###"],
    "P": ["###", "#.#", "###", "#..", "#.."],
    "Q": ["###", "#.#", "#.#", "###", "..#"],
    "R": ["##.", "#.#", "##.", "#.#", "#.#"],
    "S": ["###", "#..", "###", "..#", "###"],
    "T": ["###", ".#.", ".#.", ".#.", ".#."],
    "U": ["#.#", "#.#", "#.#", "#.#", "###"],
    "V": ["#.#", "#.#", "#.#", "#.#", ".#."],
    "W": ["#.#", "#.#", "###", "###", "#.#"],
    "X": ["#.#", "#.#", ".#.", "#.#", "#.#"],
    "Y": ["#.#", "#.#", ".#.", ".#.", ".#."],
    "Z": ["###", "..#", ".#.", "#..", "###"],
    "0": ["###", "#.#", "#.#", "#.#", "###"],
    "1": [".#.", "##.", ".#.", ".#.", "###"],
    "2": ["##.", "..#", ".#.", "#..", "###"],
    "3": ["##.", "..#", "##.", "..#", "##."],
    "4": ["#.#", "#.#", "###", "..#", "..#"],
    "5": ["###", "#..", "##.", "..#", "##."],
    "6": ["###", "#..", "###", "#.#", "###"],
    "7": ["###", "..#", ".#.", ".#.", ".#."],
    "8": ["###", "#.#", "###", "#.#", "###"],
    "9": ["###", "#.#", "###", "..#", "###"],
    " ": ["...", "...", "...", "...", "..."],
    "-": ["...", "...", "###", "...", "..."],
    ".": ["...", "...", "...", "...", ".#."],
    "!": [".#.", ".#.", ".#.", "...", ".#."],
}
FONT_3x5_WIDTH = 3
FONT_3x5_HEIGHT = 5


def measure_text(text, spacing=1):
    """Width of a string rendered in the 3x5 font with the given letter spacing."""
    n = len(text)
    if n == 0:
        return 0
    return n * FONT_3x5_WIDTH + (n - 1) * spacing


def draw_text(fb, text, x_start, y_start, brightness=255, spacing=1):
    """Draw a 3x5-font string into a FrameBuffer starting at (x_start, y_start).

    Unknown characters render as spaces.
    """
    x = x_start
    for ch in text.upper():
        glyph = FONT_3x5.get(ch, FONT_3x5[" "])
        for row_idx, row in enumerate(glyph):
            canvas_y = y_start + row_idx
            if canvas_y < 0 or canvas_y >= CANVAS_HEIGHT:
                continue
            for col_idx, cell in enumerate(row):
                if cell == '#':
                    fb.set(x + col_idx, canvas_y, brightness)
        x += FONT_3x5_WIDTH + spacing


def draw_text_centered_on_matrix(fb, text, start_y=None, brightness=255,
                                  step_y=5, scale_x=2, scale_y=1):
    """Draw text stacked VERTICALLY along the matrix slant, with scaling.

    Each letter sits at its own y slot (advancing by step_y per letter),
    and each letter's x position is centered on the physical LED area's center
    at that y. The word flows down the matrix following the diagonal.

    scale_x: horizontal pixel multiplier (default 2 for fat letters that read
             well on a sparse matrix)
    scale_y: vertical pixel multiplier (default 1 to keep the word fitting in
             the canvas height)
    step_y:  row advance per letter. Default 4 tightly packs the letters
             (1 row overlap between successive letters, which is fine because
             letters land at different x ranges due to the diagonal slope).
    start_y: canvas y of the top of the first letter. Default None = auto-center
             the whole word vertically with padding above and below.
    """
    h = FONT_3x5_HEIGHT * scale_y
    w = FONT_3x5_WIDTH * scale_x
    n = len(text)

    # Total rows the word occupies: (n-1)*step_y + h
    word_span = (n - 1) * step_y + h

    if start_y is None:
        # Center vertically in the canvas with equal padding above/below
        start_y = max(0, (CANVAS_HEIGHT - word_span) // 2)

    for i, ch in enumerate(text.upper()):
        glyph = FONT_3x5.get(ch, FONT_3x5[" "])
        y_top = start_y + i * step_y
        y_middle = y_top + h // 2
        if y_top < 0 or y_middle >= CANVAS_HEIGHT:
            continue
        center_x = physical_center_x(y_middle)
        x_start = center_x - w // 2
        for row_idx in range(FONT_3x5_HEIGHT):
            for sy in range(scale_y):
                canvas_y = y_top + row_idx * scale_y + sy
                if canvas_y < 0 or canvas_y >= CANVAS_HEIGHT:
                    continue
                row = glyph[row_idx]
                for col_idx, cell in enumerate(row):
                    if cell == '#':
                        for sx in range(scale_x):
                            fb.set(x_start + col_idx * scale_x + sx,
                                   canvas_y, brightness)


def cmd_text_static(fd, text):
    """Render a static text string on the matrix following the diagonal."""
    fb = FrameBuffer()
    draw_text_centered_on_matrix(fb, text)
    send_frame(fd, fb.to_led_buffer())
    print(f"AniMe: text '{text.upper()}'")


def preview_framebuffer(fb, show_led_bounds=True):
    """Print the canvas to terminal for debug / preview.

    Uses brightness-level characters. When show_led_bounds is True, pixels
    inside the physical LED area use '#' and pixels outside (where no LED
    exists) use '-' for set pixels. Blank positions use '.' inside the LED
    area and ' ' outside.
    """
    def led_exists(x, y):
        if y < 0 or y >= CANVAS_HEIGHT:
            return False
        if y < 14:
            # Triangle: even rows use even img_x, odd rows use odd img_x.
            # An LED exists at (img_x, img_y) if img_x in [0, 2*y+1]
            return 0 <= x <= 2 * y + 1
        # Rectangle: x range is [2*(y-14), 2*(y-14)+29]
        lo = 2 * (y - 14)
        return lo <= x <= lo + 29

    for y in range(CANVAS_HEIGHT):
        line = []
        for x in range(CANVAS_WIDTH):
            on = fb.get(x, y) > 0
            in_bounds = led_exists(x, y) if show_led_bounds else True
            if on and in_bounds:
                line.append('#')
            elif on and not in_bounds:
                line.append('x')  # set but outside LED area (wasted)
            elif not on and in_bounds:
                line.append('.')
            else:
                line.append(' ')
        print(f"{y:2d} |{''.join(line)}|")
    print()
    print("Legend: # = on+inside LED area, x = on+outside (wasted), . = off+inside, space = off+outside")


def cmd_preview(text):
    """Render text to a FrameBuffer and print the canvas to terminal.

    No hardware needed. Lets us debug layout and alignment without flashing
    the lid each time.
    """
    fb = FrameBuffer()
    draw_text_centered_on_matrix(fb, text)
    print(f"\nPreview: text '{text.upper()}' on 68x34 canvas")
    print(f"(canvas dims: {CANVAS_WIDTH} wide x {CANVAS_HEIGHT} tall)\n")
    preview_framebuffer(fb)


# =========================================================================
# Patterns and animations
# =========================================================================


def cmd_fill(fd, brightness):
    fb = FrameBuffer()
    fb.fill(brightness)
    send_frame(fd, fb.to_led_buffer())
    print(f"AniMe: filled at brightness {brightness}/255")


def cmd_off(fd):
    cmd_fill(fd, 0)
    print("AniMe: off")


def cmd_test(fd):
    """Legacy scrolling diagonal stripe pattern on the canvas."""
    print("AniMe: test pattern (Ctrl+C to stop)")
    fb = FrameBuffer()
    try:
        frame = 0
        while True:
            for y in range(CANVAS_HEIGHT):
                for x in range(CANVAS_WIDTH):
                    fb.set(x, y, 0xFF if (x + y + frame) % 20 < 10 else 0x10)
            send_frame(fd, fb.to_led_buffer())
            frame += 1
            time.sleep(1.0 / 15)
    except KeyboardInterrupt:
        cmd_off(fd)
        print("\nStopped.")


def cmd_gradient(fd):
    """Vertical gradient: dark at top, bright at bottom."""
    fb = FrameBuffer()
    for y in range(CANVAS_HEIGHT):
        b = int((y / (CANVAS_HEIGHT - 1)) * 255)
        for x in range(CANVAS_WIDTH):
            fb.set(x, y, b)
    send_frame(fd, fb.to_led_buffer())
    print("AniMe: gradient")


def cmd_single_pixel(fd, x, y):
    """Set a single pixel to max and everything else to 0. Debug tool."""
    fb = FrameBuffer()
    fb.set(x, y, 255)
    send_frame(fd, fb.to_led_buffer())
    print(f"AniMe: single pixel at ({x}, {y})")


def cmd_corner_test(fd):
    """Light up the four corners of the canvas at full brightness, hold."""
    fb = FrameBuffer()
    fb.set(0, 0, 255)
    fb.set(CANVAS_WIDTH - 1, 0, 255)
    fb.set(0, CANVAS_HEIGHT - 1, 255)
    fb.set(CANVAS_WIDTH - 1, CANVAS_HEIGHT - 1, 255)
    send_frame(fd, fb.to_led_buffer())
    print("AniMe: corners lit at (0,0) (67,0) (0,33) (67,33)")


def cmd_caduceus_static(fd):
    """Show the caduceus, still."""
    fb = FrameBuffer()
    draw_caduceus(fb)
    send_frame(fd, fb.to_led_buffer())
    print("AniMe: caduceus (static)")


def cmd_sparkles(fd, fps=15):
    """Random twinkling LEDs across the matrix with a soft background glow.

    Each frame picks random positions and lights them brightly while
    fading out previous ones. Background stays at dim ambient.
    """
    import random
    print("AniMe: sparkles (Ctrl+C to stop)")
    fb = FrameBuffer()
    sparkle_count = 25
    bg_level = 18
    frame_period = 1.0 / fps
    try:
        while True:
            # Dim background fill over the whole canvas (packer drops off-matrix)
            fb.fill(bg_level)
            # Scatter bright sparkles at random valid positions
            for _ in range(sparkle_count):
                y = random.randint(0, CANVAS_HEIGHT - 1)
                # Pick x inside the physical LED area for that y so every
                # sparkle lights a real LED
                if y < 14:
                    x = random.randint(0, 2 * y + 1)
                else:
                    lo = 2 * (y - 14)
                    x = random.randint(lo, lo + 29)
                brightness = random.choice([128, 180, 220, 255])
                fb.set(x, y, brightness)
            send_frame(fd, fb.to_led_buffer())
            time.sleep(frame_period)
    except KeyboardInterrupt:
        cmd_off(fd)
        print("\nStopped.")


def cmd_plasma(fd, fps=20):
    """Smooth flowing gradient using sine-wave math. Looks like a plasma lamp."""
    print("AniMe: plasma (Ctrl+C to stop)")
    fb = FrameBuffer()
    frame_period = 1.0 / fps
    try:
        t = 0.0
        while True:
            for y in range(CANVAS_HEIGHT):
                for x in range(CANVAS_WIDTH):
                    v = (
                        math.sin(x * 0.15 + t)
                        + math.sin(y * 0.22 + t * 1.3)
                        + math.sin((x + y) * 0.10 + t * 0.7)
                        + math.sin(math.hypot(x - 34, y - 17) * 0.18 + t * 1.1)
                    )
                    # Normalize to 0-255
                    brightness = int((v + 4) * (255 / 8))
                    brightness = 0 if brightness < 0 else (255 if brightness > 255 else brightness)
                    fb.set(x, y, brightness)
            send_frame(fd, fb.to_led_buffer())
            t += 0.12
            time.sleep(frame_period)
    except KeyboardInterrupt:
        cmd_off(fd)
        print("\nStopped.")


def cmd_wave(fd, fps=20):
    """A bright diagonal line sweeps across the matrix, leaving a trailing glow."""
    print("AniMe: wave (Ctrl+C to stop)")
    fb = FrameBuffer()
    frame_period = 1.0 / fps
    head = 0
    tail_length = 14
    max_head = CANVAS_WIDTH + CANVAS_HEIGHT
    try:
        while True:
            fb.fill(0)
            # Diagonal wave: points where x + y ~ head
            for y in range(CANVAS_HEIGHT):
                for offset in range(tail_length):
                    # Diagonal position with offset for the trail
                    x = head - y - offset
                    if 0 <= x < CANVAS_WIDTH:
                        # Brightness fades with offset from the head
                        brightness = max(0, 255 - offset * 20)
                        fb.set(x, y, brightness)
            send_frame(fd, fb.to_led_buffer())
            head += 2
            if head > max_head:
                head = 0
            time.sleep(frame_period)
    except KeyboardInterrupt:
        cmd_off(fd)
        print("\nStopped.")


def cmd_ripple(fd, fps=15):
    """Expanding 1-pixel rings from the center. Slow, calm ripple effect.

    Each ring is exactly 1 pixel thick. Background stays fully black so
    the ripples stand out as glowing waves.
    """
    print("AniMe: ripple (Ctrl+C to stop)")
    fb = FrameBuffer()
    frame_period = 1.0 / fps
    # Center near the middle of the rectangle section
    cx, cy = 34, 20
    t = 0.0
    try:
        while True:
            fb.fill(0)
            for y in range(CANVAS_HEIGHT):
                for x in range(CANVAS_WIDTH):
                    dist = math.hypot(x - cx, y - cy)
                    # Spawn rings at t, t+12, t+24, t+36 mod 48 so there
                    # are 4 concurrent rings spaced out
                    for r_offset in range(0, 48, 12):
                        ring = (t + r_offset) % 48
                        # 1-pixel thick ring: pixel is lit only if its distance
                        # rounds to the ring radius
                        if abs(dist - ring) < 0.6:
                            # Fade with age (bigger ring = dimmer)
                            fade = max(40, 255 - int(ring * 5))
                            fb.set(x, y, max(fb.get(x, y), fade))
            send_frame(fd, fb.to_led_buffer())
            t += 0.25  # slow expansion: ~4 seconds per ring cycle
            time.sleep(frame_period)
    except KeyboardInterrupt:
        cmd_off(fd)
        print("\nStopped.")


def cmd_caduceus_pulse(fd, fps=15):
    """Render the caduceus and pulse its brightness via a sine wave."""
    print("AniMe: caduceus pulse (Ctrl+C to stop)")
    base = FrameBuffer()
    draw_caduceus(base)
    frame_period = 1.0 / fps
    cycle_period = 2.0  # seconds per breath
    try:
        t0 = time.monotonic()
        while True:
            t = time.monotonic() - t0
            phase = (t % cycle_period) / cycle_period
            scale = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(phase * 2 * math.pi - math.pi / 2))
            frame = base.copy()
            frame.apply_scale(scale)
            send_frame(fd, frame.to_led_buffer())
            time.sleep(frame_period)
    except KeyboardInterrupt:
        cmd_off(fd)
        print("\nStopped.")


# =========================================================================
# CLI
# =========================================================================

def main():
    parser = argparse.ArgumentParser(
        description="beastctl -- AniMe Vision controller for ROG SCAR 18 G835LX")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--test", action="store_true",
                       help="Scrolling diagonal stripe pattern")
    group.add_argument("--gradient", action="store_true",
                       help="Vertical brightness gradient")
    group.add_argument("--fill", type=int, metavar="BRIGHTNESS",
                       help="Fill all LEDs (0-255)")
    group.add_argument("--off", action="store_true",
                       help="Turn off all LEDs")
    group.add_argument("--pixel", nargs=2, type=int, metavar=("X", "Y"),
                       help="Light a single pixel at (x, y) on the 68x34 canvas (debug)")
    group.add_argument("--corners", action="store_true",
                       help="Light the four corners of the 68x34 canvas (debug)")
    group.add_argument("--caduceus", action="store_true",
                       help="Static caduceus")
    group.add_argument("--caduceus-pulse", action="store_true",
                       help="Breathing caduceus pulse animation (Ctrl+C to stop)")
    group.add_argument("--text", type=str, metavar="STRING",
                       help="Render a text string on the matrix (3x5 font, stacked diagonally)")
    group.add_argument("--preview", type=str, metavar="STRING",
                       help="Preview a text render in the terminal without touching the lid")
    group.add_argument("--sparkles", action="store_true",
                       help="Random twinkling LEDs with soft background glow (Ctrl+C to stop)")
    group.add_argument("--plasma", action="store_true",
                       help="Smooth flowing plasma gradient (Ctrl+C to stop)")
    group.add_argument("--wave", action="store_true",
                       help="Diagonal wave sweeping across the matrix (Ctrl+C to stop)")
    group.add_argument("--ripple", action="store_true",
                       help="Expanding ripples from the center (Ctrl+C to stop)")

    args = parser.parse_args()

    # Make SIGTERM (systemd stop, pkill -15) raise KeyboardInterrupt so the
    # animation loops' existing try/except branches call cmd_off(fd) and
    # blank the lid before exit. Without this, the process dies mid-frame
    # and the matrix stays frozen on the last rendered frame.
    def _sigterm_to_interrupt(_signum, _frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, _sigterm_to_interrupt)

    # Preview mode doesn't need hardware
    if args.preview:
        cmd_preview(args.preview)
        return

    fd = open_device()
    try:
        if args.test:
            cmd_test(fd)
        elif args.gradient:
            cmd_gradient(fd)
        elif args.fill is not None:
            cmd_fill(fd, args.fill)
        elif args.off:
            cmd_off(fd)
        elif args.pixel:
            cmd_single_pixel(fd, args.pixel[0], args.pixel[1])
        elif args.corners:
            cmd_corner_test(fd)
        elif args.caduceus:
            cmd_caduceus_static(fd)
        elif args.caduceus_pulse:
            cmd_caduceus_pulse(fd)
        elif args.text:
            cmd_text_static(fd, args.text)
        elif args.sparkles:
            cmd_sparkles(fd)
        elif args.plasma:
            cmd_plasma(fd)
        elif args.wave:
            cmd_wave(fd)
        elif args.ripple:
            cmd_ripple(fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
