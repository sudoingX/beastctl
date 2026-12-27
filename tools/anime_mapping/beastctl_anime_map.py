#!/usr/bin/env python3
"""
AniMe Vision LED mapping diagnostic.
Lights up sections of the pixel buffer one at a time
so you can see which buffer ranges map to which physical areas.
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))
from beastctl_anime import (
    TOTAL_PIXELS, open_device, send_frame, cmd_off
)

CHUNK = 50  # pixels per chunk


def map_chunks(dev):
    """Light up the buffer in chunks to find active LED regions."""
    total_chunks = (TOTAL_PIXELS + CHUNK - 1) // CHUNK
    print(f"Total pixel buffer: {TOTAL_PIXELS} positions")
    print(f"Scanning in chunks of {CHUNK} pixels ({total_chunks} chunks)")
    print("Watch the matrix. Press Enter to advance, 'q' to quit.")
    print()

    for i in range(total_chunks):
        start = i * CHUNK
        end = min(start + CHUNK, TOTAL_PIXELS)
        pixels = bytearray(TOTAL_PIXELS)
        for j in range(start, end):
            pixels[j] = 0xFF
        send_frame(dev, bytes(pixels))
        label = f"Chunk {i:3d}: pixels {start:5d}-{end-1:5d}"
        resp = input(f"  {label}  [Enter=next, s=skip 5, q=quit, lit/dark?] ")
        if resp.lower() == 'q':
            break
        if resp.lower() == 's':
            # skip ahead 5 chunks
            for _ in range(4):
                i += 1


def map_rows(dev):
    """Try lighting up potential row boundaries.

    AniMe Vision matrices typically have rows of varying width.
    Common ROG AniMe layouts: ~55 columns, ~33 rows, but offset diagonally.
    """
    print("Testing row-based patterns...")
    print("This fills every Nth pixel to find the row width.")
    print()

    for row_width in [33, 36, 39, 42, 45, 48, 51, 54, 55, 57, 60]:
        pixels = bytearray(TOTAL_PIXELS)
        # Light up first pixel of each "row"
        for pos in range(0, TOTAL_PIXELS, row_width):
            pixels[pos] = 0xFF
            if pos + 1 < TOTAL_PIXELS:
                pixels[pos + 1] = 0x80  # dimmer neighbor for visibility
        send_frame(dev, bytes(pixels))
        resp = input(f"  Row width = {row_width}: do the lit pixels form a column? [y/n/q] ")
        if resp.lower() == 'q':
            break
        if resp.lower() == 'y':
            print(f"  >>> Row width is likely {row_width}!")
            break


def find_edges(dev):
    """Binary search for first and last active LED in the buffer."""
    print("Finding first active LED...")

    # Find first lit pixel
    first = None
    for start in range(0, TOTAL_PIXELS, 10):
        pixels = bytearray(TOTAL_PIXELS)
        for j in range(start, min(start + 10, TOTAL_PIXELS)):
            pixels[j] = 0xFF
        send_frame(dev, bytes(pixels))
        resp = input(f"  Pixels {start:5d}-{min(start+9, TOTAL_PIXELS-1):5d}: any LEDs lit? [y/n/q] ")
        if resp.lower() == 'y':
            first = start
            print(f"  >>> First active region starts around pixel {start}")
            break
        if resp.lower() == 'q':
            return

    # Find last lit pixel (scan from end)
    print("Finding last active LED...")
    for start in range(TOTAL_PIXELS - 10, -1, -10):
        pixels = bytearray(TOTAL_PIXELS)
        end = min(start + 10, TOTAL_PIXELS)
        for j in range(max(start, 0), end):
            pixels[j] = 0xFF
        send_frame(dev, bytes(pixels))
        resp = input(f"  Pixels {max(start,0):5d}-{end-1:5d}: any LEDs lit? [y/n/q] ")
        if resp.lower() == 'y':
            print(f"  >>> Last active region ends around pixel {end-1}")
            break
        if resp.lower() == 'q':
            return


def main():
    dev = open_device()
    try:
        print("=== AniMe Vision LED Mapper ===")
        print()
        print("Modes:")
        print("  1. Chunk scan (light up 50-pixel sections sequentially)")
        print("  2. Row width finder (find the matrix row stride)")
        print("  3. Edge finder (find first/last active pixel)")
        print()
        mode = input("Pick mode [1/2/3]: ").strip()

        if mode == '1':
            map_chunks(dev)
        elif mode == '2':
            map_rows(dev)
        elif mode == '3':
            find_edges(dev)
        else:
            print("Invalid mode.")
    finally:
        cmd_off(dev)
        dev.close()


if __name__ == "__main__":
    main()
