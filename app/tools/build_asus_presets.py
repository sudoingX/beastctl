#!/usr/bin/env python3
"""
Fetch ASUS's own animations as raw 810-LED clips, into ~/.local/share/beastctl/asus.

Two sources, both decoded to the exact bytes the lid takes:

  1. captures/*.pcapng   Armoury Crate streaming to this laptop over USB.
                         These are already LED bytes, nothing is resampled.
  2. rog.asus.com videos Standby / Launch / Sleep / Ending, the factory set for
                         the SCAR 18. Each LED covers about 17x6 px there, so
                         every LED can be sampled on its own.

Needs numpy, Pillow and ffmpeg. The result is ASUS content for your own use, so
it goes in your data folder and never in this repo.
"""

import base64
import json
import os
import struct
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "beastctl" / "asus"
CAPS = ROOT / "captures"          # optional, your own Windows USB captures
VIDEO_BASE = ("https://dlcdnwebimgs.asus.com/files/media/"
              "982b43f2-03f0-4780-b552-cf2a58d515bf/v1/videos/")

# Lattice traced from ASUS's strix_mask.png (3768x2862, 7290 holes = 810 x 9).
HX, HY = 14.475299530, 10.134856295    # one hole step, px
LED_X0, LED_Y0 = 239.014195, 332.744289  # centre hole of LED 0, px

# Where that artwork sits inside the 1280x720 videos (sx, sy, tx, ty).
# Solved on the engraving and logo, then refined on the LEDs themselves.
VIDEO_FIT = (0.19574, 0.197835, 292.7167, 78.6047)

ROWS = [(r // 2 + 1) if r < 28 else 15 for r in range(68)]
LEDS = np.array([(2 * ((0 if r < 28 else (r - 28) // 2) + i) + r % 2, r)
                 for r, n in enumerate(ROWS) for i in range(n)], float)


def save(slug, name, note, fps, frames):
    data = b"".join(bytes(f) for f in frames)
    assert len(data) == 810 * len(frames)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{slug}.json").write_text(json.dumps({
        "name": name, "note": note, "fps": fps, "n": len(frames),
        "data": base64.b64encode(data).decode()}))
    print(f"{slug:18s} {len(frames):4d} frames @ {fps} fps")


# ------------------------------------------------------------ USB captures

def lid_frames(path):
    """Yield (timestamp, 810 bytes) for each committed lid frame in a pcapng."""
    d, o, p1, p2 = path.read_bytes(), 0, None, None
    while o + 12 <= len(d):
        kind, length = struct.unpack_from("<II", d, o)
        if length < 12:
            break
        if kind == 6:
            _, hi, lo, cap, _ = struct.unpack_from("<IIIII", d, o + 8)
            pkt = d[o + 28:o + 28 + cap]
            if len(pkt) > 27:
                body = pkt[struct.unpack_from("<H", pkt, 0)[0]:]
                if len(body) == 648 and body[8] == 0x5E and body[9] == 0xC0:
                    r = body[8:]
                    if r[2] == 2 and r[3] == 0x01:
                        p1 = r[7:634]
                    elif r[2] == 2 and r[3] == 0x74:
                        p2 = r[7:190]
                    elif r[2] == 3 and p1 and p2:
                        yield (hi << 32 | lo) * 1e-6, p1 + p2
                        p1 = p2 = None
        o += length


def ids(frames):
    seen = {}
    return [seen.setdefault(f, len(seen)) for f in frames]


def from_captures():
    f = [x for _, x in lid_frames(CAPS / "keyboard_rgb/keyboard_rgb_blue_to_red.pcapng")]
    save("rog-scroll", "ROG scroll", "Armoury Crate, captured over USB", 15.625, f[62:125])

    f = [x for _, x in lid_frames(CAPS / "device_info/baseline_armoury_crate_startup.pcapng")]
    dark = bytes(810)
    # one loop runs from the binary flash to the next binary flash
    lit = [sum(1 for b in x if b > 100) > 560 for x in f]
    starts = [i for i in range(1, len(f)) if lit[i] and not lit[i - 1] and f[i - 1] == dark]
    gaps = np.diff(starts)
    want = int(np.median(gaps[gaps > 40]))
    i = next(k for k, g in enumerate(gaps) if g == want)
    save("rog-binary", "ROG binary", "Armoury Crate, captured over USB", 15.625,
         f[starts[i]:starts[i + 1]])

    f = [x for _, x in lid_frames(CAPS / "anime_vision/anime_vision_preset_change.pcapng")]
    s = ids(f)
    marks = [i for i, v in enumerate(s) if v == 134 and i > 1100]
    save("rog-glitch", "ROG glitch", "Armoury Crate, captured over USB", 15.625,
         f[marks[-2]:marks[-1]])


# --------------------------------------------------------- official videos

def bilinear(a, p):
    x = np.clip(p[:, 0], 0, a.shape[-1] - 2)
    y = np.clip(p[:, 1], 0, a.shape[-2] - 2)
    xi, yi = x.astype(int), y.astype(int)
    fx, fy = x - xi, y - yi
    return (a[..., yi, xi] * (1 - fx) * (1 - fy) + a[..., yi, xi + 1] * fx * (1 - fy)
            + a[..., yi + 1, xi] * (1 - fx) * fy + a[..., yi + 1, xi + 1] * fx * fy)


def from_videos():
    names = {
        "strix-standby": ("SCAR_Standby_Type02", "STRIX", "Factory standby animation"),
        "game-on": ("SCAR_Launch_Type02", "GAME ON", "Factory power-on animation"),
        "strix-sleep": ("SCAR_Sleep_Type02", "STRIX sleep", "Factory sleep animation"),
        "see-ya": ("SCAR_Ending_Type02-1", "SEE YA", "Factory shutdown animation"),
    }
    raw = {}
    sx, sy, tx, ty = VIDEO_FIT
    centres = np.c_[(LED_X0 + 3 * HX * LEDS[:, 0]) * sx + tx,
                    (LED_Y0 + 3 * HY * LEDS[:, 1]) * sy + ty]
    with tempfile.TemporaryDirectory() as tmp:
        for slug, (video, _, _) in names.items():
            mp4 = Path(tmp) / f"{slug}.mp4"
            req = urllib.request.Request(f"{VIDEO_BASE}{video}-transcode.mp4",
                                         headers={"User-Agent": "Mozilla/5.0"})
            mp4.write_bytes(urllib.request.urlopen(req, timeout=60).read())
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4),
                            str(Path(tmp) / f"{slug}-%03d.png")], check=True)
            raw[slug] = np.stack([
                np.asarray(Image.open(p).convert("L").filter(ImageFilter.GaussianBlur(2.1)),
                           dtype=np.float32)
                for p in sorted(Path(tmp).glob(f"{slug}-*.png"))])
    lid = np.min(np.stack([v.min(0) for v in raw.values()]), 0)     # unlit lid
    lum = {k: bilinear(v - lid, centres) for k, v in raw.items()}
    gain = np.percentile(np.concatenate(list(lum.values())), 99.3, axis=0)
    gain = np.maximum(gain, np.median(gain) * .75)                  # per-LED full white

    for slug, (_, name, note) in names.items():
        g = np.clip(lum[slug] / gain, 0, 1)
        g[g < .14] = 0
        g[g > .80] = 1
        for t in range(1, len(g)):                                  # codec shimmer
            hold = np.abs(g[t] - g[t - 1]) < .12
            g[t][hold] = g[t - 1][hold]
        # ASUS's own transfer curve, read off the captures: 255 * (i/31)^2
        frames = np.round(255 * (np.round(g * 31) / 31) ** 2).astype(np.uint8)
        save(slug, name, note, 30, frames)
        if slug == "strix-standby":
            still = frames[40]
            save("strix-still", "STRIX still", "One frame of the factory standby", 1, [still])


if __name__ == "__main__":
    if (CAPS / "keyboard_rgb").is_dir():
        from_captures()
    if "--no-video" not in sys.argv:
        from_videos()
