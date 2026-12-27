#!/usr/bin/env python3
"""
beastctl keyboard RGB v6 -- correct protocol from asusctl source.
All commands through hidraw on interface 0. No interface 1 needed.

Zone mode: 5D B3 packet with embedded RGB at bytes 4-6.
Per-key mode: 5D BC packet family, 11 packets + init, RGB at row/col offsets.

Missing piece for cold start: "ASUS Tech.Inc." init handshake (Feature Reports)
sent to report IDs 0x5A, 0x5D, 0x5E. The kernel hid-asus driver does this at
boot, but if the EC state is reset we re-send it explicitly.
"""

import argparse
import fcntl
import os
import sys
import time

HIDRAW = None  # auto-detected

# ASUS Tech.Inc. init string
ASUS_INIT = bytes([0x41, 0x53, 0x55, 0x53, 0x20, 0x54, 0x65, 0x63,
                   0x68, 0x2e, 0x49, 0x6e, 0x63, 0x2e, 0x00])

# Per-key (row, col) map. Row = which of the 11 packets (0-10).
# Col = byte offset within the packet where the R byte lives. G and B follow.
# Sourced from asusctl/rog-aura/src/keyboard/advanced.rs rgb_for_led_code()
# for the per-key keyboard family (g814ji-per-key profile).
KEY_MAP = {
    # Top function row
    "vol_down": (0, 15), "vol_up": (0, 18), "mic_mute": (0, 21), "rog": (0, 24),
    "esc": (1, 24),
    "f1": (1, 30), "f2": (1, 33), "f3": (1, 36), "f4": (1, 39),
    "f5": (1, 45), "f6": (1, 48), "f7": (1, 51), "f8": (1, 54),
    "f9": (2, 12), "f10": (2, 15), "f11": (2, 18), "f12": (2, 21),
    "del": (2, 24),
    # Number row
    "tilde": (2, 39),
    "1": (2, 42), "2": (2, 45), "3": (2, 48), "4": (2, 51), "5": (2, 54),
    "6": (3, 9), "7": (3, 12), "8": (3, 15), "9": (3, 18), "0": (3, 21),
    "hyphen": (3, 24), "equals": (3, 27),
    "backspace_1": (3, 30), "backspace_2": (3, 33), "backspace_3": (3, 36),
    "home": (3, 39),
    # QWERTY row
    "tab": (3, 54),
    "q": (4, 9), "w": (4, 12), "e": (4, 15), "r": (4, 18), "t": (4, 21),
    "y": (4, 24), "u": (4, 27), "i": (4, 30), "o": (4, 33), "p": (4, 36),
    "lbracket": (4, 39), "rbracket": (4, 42), "backslash": (4, 45),
    "pgup": (4, 54),
    # Home row
    "caps": (5, 21),
    "a": (5, 24), "s": (5, 27), "d": (5, 30), "f": (5, 33), "g": (5, 36),
    "h": (5, 39), "j": (5, 42), "k": (5, 45), "l": (5, 48),
    "semicolon": (5, 51), "quote": (5, 54),
    # Return row
    "return_1": (6, 9), "return_2": (6, 12), "return_3": (6, 15), "return_4": (6, 18),
    "pgdn": (6, 21),
    "lshift": (6, 36),
    # ZXCV row
    "z": (6, 42), "x": (6, 45), "c": (6, 48), "v": (6, 51), "b": (6, 54),
    "n": (7, 9), "m": (7, 12),
    "comma": (7, 15), "period": (7, 18), "fwdslash": (7, 21),
    "rshift_1": (7, 24), "rshift_2": (7, 27), "rshift_3": (7, 30), "rshift_4": (7, 33),
    "end": (7, 36),
    # Bottom row
    "lctrl": (7, 51), "lfn": (7, 54),
    "meta": (8, 9), "lalt": (8, 12),
    "space_1": (8, 15), "space_2": (8, 18), "space_3": (8, 21), "space_4": (8, 24), "space_5": (8, 27),
    "ralt": (8, 30), "prtsc": (8, 33), "rctrl": (8, 36),
    "up": (8, 42),
    "rfn": (8, 51),
    "left": (9, 54),
    "down": (10, 9), "right": (10, 12),
}

# WASD test target keys
WASD_KEYS = ["w", "a", "s", "d"]

# Zone byte values for the 5D B3 packet, sourced from asusctl AuraZone enum
# in rog-aura/src/builtin_modes.rs.
#
# IMPORTANT: On the SCAR 18 G835L, this byte is IGNORED. The G835L is a
# per-key keyboard and treats every 5D B3 packet as setting the whole keyboard.
# For the eye and the base on their own, use beastctl_lights.py, not this byte.
ZONE_MAP = {
    "all": 0,            # all keys, no zoning
    "none": 0,           # alias
    "key1": 1,           # leftmost keyboard zone (only meaningful on multi-zone keyboards)
    "key2": 2,
    "key3": 3,
    "key4": 4,           # rightmost keyboard zone
    "logo": 5,           # lid logo (only on certain models)
    "barleft": 6,        # lightbar left (only on certain models)
    "barright": 7,       # lightbar right (only on certain models)
}

# Zoned 5D BC packet positions, for other boards. On the G835L it turns everything dark.
# This is a SINGLE 64-byte packet (not 11 like per-key).
# Each name maps to the byte offset where the R byte lives. G and B follow at +1, +2.
# Source: asusctl rog-aura/src/keyboard/advanced.rs rgb_for_led_code() with zoned=true.
ZONED_POSITIONS = {
    "singlezone": 9,        # whole keyboard color (single-zone keyboards) / leftmost on multi-zone
    "kb_left": 9,           # 4-zone keyboard: leftmost (alias)
    "kb_left_mid": 12,      # 4-zone keyboard: left-center
    "kb_right_mid": 15,     # 4-zone keyboard: right-center
    "kb_right": 18,         # 4-zone keyboard: rightmost
    "lightbar_right": 27,
    "lightbar_right_corner": 30,
    "lightbar_right_bottom": 33,
    "lightbar_left_bottom": 36,
    "lightbar_left_corner": 39,
    "lightbar_left": 42,
}


def find_hidraw():
    for name in sorted(os.listdir("/sys/class/hidraw")):
        try:
            with open(f"/sys/class/hidraw/{name}/device/uevent") as f:
                content = f.read()
            # Two interfaces share this id, the one we want has report id 0x5D.
            with open(f"/sys/class/hidraw/{name}/device/report_descriptor", "rb") as f:
                ours = b"\x85\x5d" in f.read()
            if "0B05" in content and "19B6" in content and ours:
                return f"/dev/{name}"
        except (OSError, IOError):
            continue
    return None


def hidiocsfeature(length):
    return (3 << 30) | (length << 16) | (0x48 << 8) | 0x06


class Keyboard:
    def __init__(self):
        self.fd = None

    def open(self):
        path = find_hidraw()
        if not path:
            print("ERROR: No hidraw for N-KEY device")
            sys.exit(1)
        self.fd = os.open(path, os.O_WRONLY)
        print(f"Opened {path}")

    def close(self):
        if self.fd is not None:
            os.close(self.fd)

    def set_feature(self, data):
        """Send Feature Report via ioctl HIDIOCSFEATURE."""
        buf = bytearray(data)
        fcntl.ioctl(self.fd, hidiocsfeature(len(buf)), buf)

    def write_output(self, data):
        """Send Output Report via write."""
        os.write(self.fd, data)

    def init_handshake(self):
        """Send ASUS Tech.Inc. init to report IDs 0x5A, 0x5D, 0x5E."""
        for report_id in [0x5A, 0x5D, 0x5E]:
            pkt = bytes([report_id]) + ASUS_INIT
            self.set_feature(pkt)
            time.sleep(0.01)
        print("Init handshake sent")

    def set_zone_color(self, r, g, b, zone=0, mode=0, speed=0xEB,
                       direction=0, r2=0, g2=0, b2=0):
        """Set zone mode with static or effect color.

        Packet structure (5D B3 family, 17 bytes), confirmed from asusctl source:
            byte 0:  0x5D                report ID
            byte 1:  0xB3                zone mode marker
            byte 2:  zone                zone ID (0=all, 1-4=key zones, 5=logo, 6/7=lightbar)
            byte 3:  mode                0=static, 1=breathing, 2=color_cycle, 3=wave, ...
            bytes 4-6: R, G, B           primary color
            byte 7:  speed               0xEB = medium
            byte 8:  direction           0 = default
            byte 9:  0
            bytes 10-12: R2, G2, B2      secondary color (for 2-color modes like breathing)
            bytes 13-16: 0
        """
        pkt = bytearray(17)
        pkt[0] = 0x5D
        pkt[1] = 0xB3
        pkt[2] = zone & 0xFF
        pkt[3] = mode & 0xFF
        pkt[4] = r & 0xFF
        pkt[5] = g & 0xFF
        pkt[6] = b & 0xFF
        pkt[7] = speed & 0xFF
        pkt[8] = direction & 0xFF
        pkt[10] = r2 & 0xFF
        pkt[11] = g2 & 0xFF
        pkt[12] = b2 & 0xFF
        self.write_output(bytes(pkt))
        time.sleep(0.01)

    def per_key_init(self):
        """Send the custom-mode init packet (5D BC + zeros, 64 bytes).

        Required when switching from builtin (zone) mode to custom (per-key
        or zoned 5D BC) mode. Needs ~50ms delay before the data packets are
        sent; the device takes time to fully transition modes.
        """
        pkt = bytearray(64)
        pkt[0] = 0x5D
        pkt[1] = 0xBC
        self.write_output(bytes(pkt))
        time.sleep(0.05)

    def set_zoned(self, zone_colors, multizoned=True):
        """Send a single 5D BC zoned packet that addresses logo/lightbar/zones.

        zone_colors: dict of {zone_name: (r, g, b)}. Names are keys in ZONED_POSITIONS.
        multizoned: True for multi-zone keyboards (sets header byte 4 = 0x04),
                    False for single-zone keyboards (header byte 4 = 0x00).

        This is the 5D BC zoned variant. It coexists with per-key 5D BC
        in the same custom mode but uses one packet instead of 11.
        Sends the per-key init first (mode transition), then the single packet.
        """
        # Init custom mode (transitions from any zone state)
        self.per_key_init()

        pkt = bytearray(64)
        pkt[0] = 0x5D
        pkt[1] = 0xBC
        pkt[2] = 0x01                   # zoned flag (vs 0x00 for per-key)
        pkt[3] = 0x01
        pkt[4] = 0x04 if multizoned else 0x00

        for zone_name, (r, g, b) in zone_colors.items():
            zone_name = zone_name.lower()
            if zone_name not in ZONED_POSITIONS:
                print(f"WARNING: unknown zoned position '{zone_name}', skipping")
                continue
            col = ZONED_POSITIONS[zone_name]
            pkt[col] = r & 0xFF
            pkt[col + 1] = g & 0xFF
            pkt[col + 2] = b & 0xFF

        self.write_output(bytes(pkt))
        time.sleep(0.005)

    def set_per_key(self, key_colors):
        """Send full per-key RGB frame.

        key_colors: dict of {key_name: (r, g, b)}. Keys not in dict default to off.
        Sends the init packet, builds the 11 64-byte data packets with the
        proper headers, fills RGB at the (row, col) positions from KEY_MAP,
        and writes all packets via hidraw.

        Caller must invoke .apply() after this to commit the frame.
        """
        # Init: switch to custom mode and clear state
        self.per_key_init()

        # Build 11 packets, each 64 bytes, with the proper headers
        packets = []
        for n in range(11):
            pkt = bytearray(64)
            pkt[0] = 0x5D
            pkt[1] = 0xBC
            pkt[2] = 0x00          # per-key flag
            pkt[3] = 0x01
            pkt[4] = 0x01
            pkt[5] = 0x01
            pkt[6] = (n << 4) & 0xFF  # key group
            pkt[7] = 0x08 if n == 10 else 0x10  # addressing flag
            pkt[8] = 0x00
            packets.append(pkt)

        # Fill in colors at (row, col) positions
        for key_name, (r, g, b) in key_colors.items():
            if key_name not in KEY_MAP:
                print(f"WARNING: unknown key '{key_name}', skipping")
                continue
            row, col = KEY_MAP[key_name]
            if row >= 11:
                print(f"WARNING: key '{key_name}' has row {row} (out of range 0-10), skipping")
                continue
            packets[row][col] = r & 0xFF
            packets[row][col + 1] = g & 0xFF
            packets[row][col + 2] = b & 0xFF

        # Send all 11 packets. ~5ms inter-packet delay is required;
        # 2ms is too fast and the device drops/misinterprets later packets.
        for pkt in packets:
            self.write_output(bytes(pkt))
            time.sleep(0.005)

    def apply(self):
        """Send SET + APPLY."""
        # SET
        pkt = bytearray(17)
        pkt[0] = 0x5D
        pkt[1] = 0xB5
        self.write_output(bytes(pkt))
        time.sleep(0.01)

        # APPLY
        pkt = bytearray(17)
        pkt[0] = 0x5D
        pkt[1] = 0xB4
        self.write_output(bytes(pkt))
        time.sleep(0.01)


def parse_hex_color(s):
    s = s.lstrip('#')
    if len(s) != 6:
        raise ValueError(f"Invalid hex color: {s}")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def parse_per_key_spec(spec):
    """Parse 'key1,key2,key3:RRGGBB' into ({key_name: (r,g,b)}, ...).

    Multiple groups separated by ';':
      'w,a,s,d:FF0000;esc,return:00FF00'
    """
    result = {}
    for group in spec.split(';'):
        if ':' not in group:
            raise ValueError(f"Invalid per-key spec '{group}', expected KEYS:RRGGBB")
        keys_part, color_part = group.split(':', 1)
        r, g, b = parse_hex_color(color_part)
        for key in keys_part.split(','):
            key = key.strip().lower()
            if key:
                result[key] = (r, g, b)
    return result


def main():
    parser = argparse.ArgumentParser(description="beastctl v6 -- keyboard RGB (zone + per-key)")
    group = parser.add_mutually_exclusive_group(required=True)
    # Zone-mode commands (whole keyboard / all zones)
    group.add_argument("--red", action="store_true")
    group.add_argument("--green", action="store_true")
    group.add_argument("--blue", action="store_true")
    group.add_argument("--white", action="store_true")
    group.add_argument("--off", action="store_true")
    group.add_argument("--color", type=str, metavar="RRGGBB")
    group.add_argument("--breathing", type=str, metavar="RRGGBB", help="Breathing effect")
    group.add_argument("--rainbow", action="store_true", help="Color cycle")
    # Individual zone targeting (5D B3 path, ignored on the G835L)
    group.add_argument("--zone-color", type=str, metavar="ZONE:RRGGBB",
                       help="Set a 5D B3 zone (all/key1/key2/key3/key4/logo/barleft/barright). NOTE: zone byte ignored on G835L.")
    group.add_argument("--zone-sweep", action="store_true",
                       help="Test 5D B3 zone sweep. NOTE: zone byte ignored on G835L, all become one color.")
    # Zoned 5D BC variant (the working path for individual zone addressing on per-key keyboards)
    group.add_argument("--zoned", type=str, metavar="SPEC",
                       help="Zoned 5D BC spec: 'singlezone:FF0000;lightbar_left:00FF00'. Names from ZONED_POSITIONS.")
    group.add_argument("--zoned-sweep", action="store_true",
                       help="Sweep all zoned 5D BC positions with distinct colors to verify physical mapping")
    # Per-key commands
    group.add_argument("--wasd-test", action="store_true",
                       help="Light W/A/S/D red, all other keys off (per-key smoke test)")
    group.add_argument("--per-key", type=str, metavar="SPEC",
                       help="Per-key spec like 'w,a,s,d:FF0000;esc,return:00FF00'")
    group.add_argument("--all-keys", type=str, metavar="RRGGBB",
                       help="Light every mapped key in one color via per-key mode. "
                            "Leaves logo/lightbar/seat at whatever state they were in "
                            "(blank via --off first for keyboard-only night mode).")
    parser.add_argument("--no-handshake", action="store_true",
                        help="Skip the ASUS Tech.Inc. handshake (use if device is already alive)")

    args = parser.parse_args()
    kbd = Keyboard()
    kbd.open()

    try:
        if not args.no_handshake:
            kbd.init_handshake()

        if args.red:
            kbd.set_zone_color(255, 0, 0)
        elif args.green:
            kbd.set_zone_color(0, 255, 0)
        elif args.blue:
            kbd.set_zone_color(0, 0, 255)
        elif args.white:
            kbd.set_zone_color(255, 255, 255)
        elif args.off:
            kbd.set_zone_color(0, 0, 0)
        elif args.color:
            r, g, b = parse_hex_color(args.color)
            kbd.set_zone_color(r, g, b)
        elif args.breathing:
            r, g, b = parse_hex_color(args.breathing)
            kbd.set_zone_color(r, g, b, mode=1)
        elif args.rainbow:
            kbd.set_zone_color(0, 0, 0, mode=2)
        elif args.zone_color:
            if ':' not in args.zone_color:
                raise ValueError("--zone-color expects ZONE:RRGGBB")
            zone_name, color_hex = args.zone_color.split(':', 1)
            zone_name = zone_name.lower().strip()
            if zone_name not in ZONE_MAP:
                raise ValueError(f"unknown zone '{zone_name}', valid: {','.join(ZONE_MAP.keys())}")
            zone_id = ZONE_MAP[zone_name]
            r, g, b = parse_hex_color(color_hex)
            kbd.set_zone_color(r, g, b, zone=zone_id)
            print(f"Zone '{zone_name}' (id={zone_id}): set to #{color_hex.upper()}")
        elif args.zone_sweep:
            # Distinct color per zone for visual verification.
            # Send all zone packets first, then SET+APPLY once at the end so
            # the EC commits all zones simultaneously.
            sweep = [
                ("key1",    (255, 0, 0)),     # red
                ("key2",    (0, 255, 0)),     # green
                ("key3",    (0, 0, 255)),     # blue
                ("key4",    (255, 255, 0)),   # yellow
                ("logo",    (0, 255, 255)),   # cyan
                ("barleft", (255, 0, 255)),   # magenta
                ("barright", (255, 255, 255)),# white
            ]
            print("Zone sweep (batch):")
            for zone_name, (r, g, b) in sweep:
                zone_id = ZONE_MAP[zone_name]
                kbd.set_zone_color(r, g, b, zone=zone_id)
                print(f"  zone {zone_id} ({zone_name}) -> ({r},{g},{b})")
                time.sleep(0.02)
            # Single apply at the end commits all queued zones together
            kbd.apply()
            print("Applied all zones.")
        elif args.zoned:
            spec_dict = parse_per_key_spec(args.zoned)  # same parser, reuses key:RRGGBB format
            kbd.set_zoned(spec_dict)
            print(f"Zoned (5D BC): set {len(spec_dict)} positions")
        elif args.zoned_sweep:
            # Distinct colors for each zoned position to verify physical mapping
            sweep = {
                "singlezone": (255, 0, 0),               # red
                "kb_left_mid": (0, 255, 0),              # green
                "kb_right_mid": (0, 0, 255),             # blue
                "kb_right": (255, 255, 0),               # yellow
                "lightbar_right": (0, 255, 255),         # cyan
                "lightbar_right_corner": (255, 0, 255),  # magenta
                "lightbar_right_bottom": (255, 128, 0),  # orange
                "lightbar_left_bottom": (128, 0, 255),   # purple
                "lightbar_left_corner": (255, 255, 255), # white
                "lightbar_left": (128, 128, 128),        # gray
            }
            print("Zoned 5D BC sweep:")
            for name, (r, g, b) in sweep.items():
                col = ZONED_POSITIONS[name]
                print(f"  col {col:2d} {name} -> ({r},{g},{b})")
            kbd.set_zoned(sweep)
        elif args.wasd_test:
            wasd_colors = {k: (255, 0, 0) for k in WASD_KEYS}
            kbd.set_per_key(wasd_colors)
            print(f"Per-key: lit {','.join(WASD_KEYS).upper()} red, rest off")
        elif args.per_key:
            key_colors = parse_per_key_spec(args.per_key)
            kbd.set_per_key(key_colors)
            print(f"Per-key: set {len(key_colors)} keys")
        elif args.all_keys:
            r, g, b = parse_hex_color(args.all_keys)
            # Fill every valid (row 0-10, col 9-60 step 3) per-key position directly.
            # Bypasses KEY_MAP because it misses numpad (asusctl g814ji profile has no numpad).
            # Row scan confirmed 197/198 positions light real LEDs; numpad Enter is the only
            # un-addressable key on G835L. Row 11 is skipped so logo/lightbar/seat stay dark.
            kbd.per_key_init()
            time.sleep(0.05)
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
                kbd.write_output(bytes(pkt))
                time.sleep(0.005)
            print(f"All-keys (full fill): every per-key LED set to #{args.all_keys.upper()}")

        # Per-key mode and zoned 5D BC mode self-apply (no SET/APPLY needed).
        # 5D B3 zone-sweep applies once at the end of its own block.
        # Everything else (zone mode color/breathing/rainbow) needs SET+APPLY.
        is_5dbc = args.wasd_test or args.per_key or args.all_keys or args.zoned or args.zoned_sweep
        is_zone_sweep = args.zone_sweep
        if not is_5dbc and not is_zone_sweep:
            kbd.apply()
        print("Done.")
    except Exception as e:
        import traceback
        traceback.print_exc()
    finally:
        kbd.close()


if __name__ == "__main__":
    main()
