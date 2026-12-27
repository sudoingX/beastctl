#!/usr/bin/env python3
"""
beastctl -- every key, the eye and the base light, each on its own, at up to 29 fps

    python3 beastctl_lights.py 1EA7FF            keys, eye and base in one color
    python3 beastctl_lights.py 1EA7FF FF3FB4     keys and eye, then the base

Device: N-KEY controller (0B05:19B6), the interface with report id 0x5D.
A frame is 13 feature reports of 64 bytes, each sent only if it changed:

    11x keys   5D BC 00 01 01 01 <first slot> <count> 00  then R G B per slot, 16 at a time
     1x base   5D BC 02 01 00 00 00 00 00                 then R G B for 12 zones
     1x eye    5D BC 00 01 04 00 00 00 00                 then R G B

"5D BC 00" once at the start switches the controller to this mode.

The key slots are a 21 per row matrix from asusctl, the base report comes from
g-helper's G835 branch. The order of the base zones was checked by eye on a
G835LX. 16,000 reports in a row went through without an error or a USB reset.
See docs/keyboard.md for the interface that does NOT survive this.

Stdlib only.
"""

import fcntl
import os
import re
import sys
import time
from pathlib import Path

LAMPS = 117                     # numbered as the laptop numbers them:
EYE, BASE = 104, 105            # 0-103 keys, 104 the eye, 105-116 base zones
SLOTS = 167                     # key matrix size on the wire


def _slots():
    """Lamp id to key matrix slots. Wide keys have several LEDs. The arrows have
    two: 121 and 141-143 on the G835LX, 139 and 159-161 on other boards."""
    m = {}

    def row(first, *slots):
        for i, s in enumerate(slots):
            m[first + i] = s if isinstance(s, tuple) else (s,)
    row(0, 2, 3, 4, 5, 6)                                                       # vol- vol+ mic fan rog
    row(5, 21, 23, 24, 25, 26, 28, 29, 30, 31, 33, 34, 35, 36, 38, 39, 40, 41)  # esc to home
    row(22, *range(42, 55), (55, 56, 57), 59, 60, 61, 62)                       # ` to backspace, pad
    row(40, *range(63, 77), 80, 81, 82, (83, 104))                              # tab to \, pad 789+
    row(58, *range(84, 96), (96, 97, 98, 99), 101, 102, 103)                    # caps to enter, pad 456
    row(74, 105, *range(107, 117), (117, 118, 119), (121, 139), 122, 123, 124, (125, 146))     # shift row, up, pad 123 enter
    row(91, 126, 127, 128, 129, (130, 131, 132, 133, 134), 135, 136, 137, (141, 159), (142, 160), (143, 161), 144, 145)
    return m


KEY_SLOTS = _slots()
# The base report runs clockwise from the front right corner.
BASE_ORDER = (111, 113, 115, 116, 114, 112, 110, 108, 106, 105, 107, 109)


def find_device():
    """The N-KEY interface that has report id 0x5D. The other one is LampArray."""
    for name in sorted(os.listdir("/sys/class/hidraw")):
        d = Path(f"/sys/class/hidraw/{name}/device")
        try:
            if re.search(r"0B05:000019B6", (d / "uevent").read_text()) and \
                    b"\x85\x5d" in (d / "report_descriptor").read_bytes():
                return f"/dev/{name}"
        except OSError:
            continue
    return None


def reports(frame):
    """117 x RGB to the 13 feature reports."""
    keys = bytearray(3 * SLOTS)
    for lamp, slots in KEY_SLOTS.items():
        for s in slots:
            keys[3 * s:3 * s + 3] = frame[3 * lamp:3 * lamp + 3]
    out = []
    for first in range(0, SLOTS, 16):
        n = min(16, SLOTS - first)
        out.append(bytes([0x5D, 0xBC, 0, 1, 1, 1, first, n, 0]) + keys[3 * first:3 * (first + n)])
    out.append(b"\x5d\xbc\x02\x01\0\0\0\0\0" + b"".join(frame[3 * i:3 * i + 3] for i in BASE_ORDER))
    out.append(b"\x5d\xbc\0\x01\x04\0\0\0\0" + frame[3 * EYE:3 * EYE + 3])
    return [bytes(r).ljust(64, b"\0") for r in out]


class Lights:
    """Holds the device open and sends frames. Raises OSError, never retries."""

    def __init__(self):
        self.fd = None
        self.last = []

    def _send(self, report):
        fcntl.ioctl(self.fd, (3 << 30) | (len(report) << 16) | (0x48 << 8) | 0x06, bytearray(report))

    def open(self):
        path = find_device()
        if not path:
            raise OSError("no keyboard light controller found")
        self.fd = os.open(path, os.O_WRONLY)     # lights never need to read the keyboard
        self.start()

    def start(self):
        self._send(b"\x5d\xbc".ljust(64, b"\0"))
        time.sleep(0.05)
        self.last = []

    def show(self, frame, full=False):
        """Send a frame, only the parts that changed unless full."""
        new = reports(frame)
        for i, r in enumerate(new):
            if full or not self.last or self.last[i] != r:
                self._send(r)
                time.sleep(0.001)
        self.last = new

    def close(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None


def main():
    try:
        colors = [bytes.fromhex(a.lstrip("#")) for a in sys.argv[1:3]]
        assert colors and all(len(c) == 3 for c in colors)
    except (ValueError, AssertionError):
        sys.exit(__doc__)
    lights = Lights()
    lights.open()
    lights.show(colors[0] * (EYE + 1) + colors[-1] * 12)
    lights.close()


if __name__ == "__main__":
    main()
