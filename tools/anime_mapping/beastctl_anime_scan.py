#!/usr/bin/env python3
"""
AniMe Vision auto-scan: sweeps a lit bar across the matrix
so you can visually see the shape and row layout.
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))
from beastctl_anime import (
    TOTAL_PIXELS, open_device, send_frame, cmd_off
)


def sweep(dev):
    """Sweep a 20-pixel bright bar across the entire buffer slowly."""
    BAR = 20
    ACTIVE_END = 1140  # skip confirmed dead zone
    print(f"Sweeping {BAR}-pixel bar across 0-{ACTIVE_END}")
    print("Watch the matrix. The bar moves through the buffer linearly.")
    print("Ctrl+C to stop.")
    print()
    try:
        for pos in range(0, ACTIVE_END, 5):
            pixels = bytearray(TOTAL_PIXELS)
            # dim background so you can see the matrix shape
            for i in range(ACTIVE_END):
                pixels[i] = 0x08
            # bright bar
            for i in range(pos, min(pos + BAR, ACTIVE_END)):
                pixels[i] = 0xFF
            send_frame(dev, bytes(pixels))
            time.sleep(0.08)
    except KeyboardInterrupt:
        pass


def row_test(dev):
    """Light up every Nth pixel to find row stride.
    If the stride matches the real row width, you'll see a vertical column."""
    print("Row stride test: lighting every Nth pixel.")
    print("When you see a clean vertical line/column, that's the row width.")
    print("Ctrl+C to stop, note the number shown.")
    print()
    try:
        for stride in range(30, 70):
            pixels = bytearray(TOTAL_PIXELS)
            # light every stride-th pixel
            for pos in range(0, 1140, stride):
                pixels[pos] = 0xFF
                # also light neighbors for visibility
                if pos + 1 < 1140:
                    pixels[pos + 1] = 0x60
            send_frame(dev, bytes(pixels))
            print(f"  stride = {stride}", end='\r')
            time.sleep(0.5)
    except KeyboardInterrupt:
        print()


def halves(dev):
    """Light up first half vs second half to see physical split."""
    MID = 570
    END = 1140

    print("First half (pixels 0-569) at full brightness...")
    pixels = bytearray(TOTAL_PIXELS)
    for i in range(MID):
        pixels[i] = 0xFF
    send_frame(dev, bytes(pixels))
    input("  Press Enter to see second half...")

    print("Second half (pixels 570-1139) at full brightness...")
    pixels = bytearray(TOTAL_PIXELS)
    for i in range(MID, END):
        pixels[i] = 0xFF
    send_frame(dev, bytes(pixels))
    input("  Press Enter to see both...")

    print("Both halves lit...")
    pixels = bytearray(TOTAL_PIXELS)
    for i in range(END):
        pixels[i] = 0xFF
    send_frame(dev, bytes(pixels))
    input("  Press Enter to continue...")


def quarters(dev):
    """Split buffer into 4 quarters, light each one."""
    END = 1140
    Q = END // 4
    labels = ["top-left?", "upper-mid?", "lower-mid?", "bottom-right?"]

    for qi in range(4):
        start = qi * Q
        end = min(start + Q, END)
        pixels = bytearray(TOTAL_PIXELS)
        for i in range(start, end):
            pixels[i] = 0xFF
        send_frame(dev, bytes(pixels))
        resp = input(f"  Quarter {qi+1} (pixels {start}-{end-1}): where on the matrix does this light up? ")
        print(f"    noted: {resp}")


def main():
    dev = open_device()
    try:
        print("=== AniMe Vision Layout Scanner ===")
        print()
        print("Modes:")
        print("  1. Sweep (moving bar across buffer, watch the path)")
        print("  2. Row stride finder (find row width)")
        print("  3. Halves (top vs bottom)")
        print("  4. Quarters (4 sections)")
        print()
        mode = input("Pick mode [1/2/3/4]: ").strip()

        if mode == '1':
            sweep(dev)
        elif mode == '2':
            row_test(dev)
        elif mode == '3':
            halves(dev)
        elif mode == '4':
            quarters(dev)
    finally:
        cmd_off(dev)
        dev.close()


if __name__ == "__main__":
    main()
