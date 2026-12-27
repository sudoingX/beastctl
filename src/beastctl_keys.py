#!/usr/bin/env python3
"""
beastctl -- which lamp is under a key that was just pressed

Only used when the person turned on key press effects (install.sh --react). It
reads the keyboard's own HID reports, turns a new press into a lamp number and
calls back with that number. Nothing is stored, logged or sent anywhere, and
without --react the installed udev rule does not even allow reading.
"""

import os
import threading
import time

from beastctl_lights import find_device

# HID usage of lamps 5 to 103, as the laptop reports them. 0 has no usable code.
_CODES = (
    0x29, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F, 0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x4C, 0x48, 0x46, 0x4A,
    0x35, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2D, 0x2E, 0x2A, 0x53, 0x54, 0x55, 0x56,
    0x2B, 0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13, 0x2F, 0x30, 0x31, 0x5F, 0x60, 0x61, 0x57,
    0x39, 0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F, 0x33, 0x34, 0x28, 0x5C, 0x5D, 0x5E,
    0xE1, 0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10, 0x36, 0x37, 0x38, 0xE5, 0x52, 0x59, 0x5A, 0x5B, 0x58,
    0xE0, 0, 0xE3, 0xE2, 0x2C, 0xE6, 0, 0xE4, 0x50, 0x51, 0x4F, 0x62, 0x63)
LAMP_OF = {code: 5 + i for i, code in enumerate(_CODES) if code}


def down(report):
    """HID usages held down in a keyboard report (id 0x01), or None if it is
    some other report. One byte of modifiers, a gap, 30 codes, then a bitmap."""
    if len(report) < 9 or report[0] != 0x01:
        return None
    keys = {0xE0 + b for b in range(8) if report[1] >> b & 1}
    keys |= {c for c in report[3:33] if c > 3}
    keys |= {8 * i + b for i, byte in enumerate(report[33:61]) for b in range(8) if byte >> b & 1}
    return keys


class Presses:
    """Calls pressed(lamp) for each new key press, from its own thread."""

    def __init__(self, pressed):
        self.pressed = pressed
        self.state = "starting"
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            fd = None
            try:
                path = find_device()
                if path:
                    fd = os.open(path, os.O_RDONLY)
                    self.state = "on"
                    held = set()
                    while True:
                        now = down(os.read(fd, 64))
                        if now is None:
                            continue
                        for code in now - held:
                            if code in LAMP_OF:
                                self.pressed(LAMP_OF[code])
                        held = now
                else:
                    self.state = "no keyboard"
            except PermissionError:
                self.state = "denied"
            except OSError:
                self.state = "waiting"          # suspend, or the device went away
            finally:
                if fd is not None:
                    os.close(fd)
            time.sleep(3)
