#!/usr/bin/env python3
"""
Brute-force search pcapng captures for HID command patterns.
Searches all packet data for known byte sequences regardless of header format.
"""

import struct
import sys
import os


def extract_packets(filepath):
    """Extract raw packet data from pcapng."""
    packets = []
    with open(filepath, 'rb') as f:
        data = f.read()

    pos = 0
    while pos < len(data) - 12:
        block_type = struct.unpack_from('<I', data, pos)[0]
        block_len = struct.unpack_from('<I', data, pos + 4)[0]

        if block_len < 12 or pos + block_len > len(data):
            break

        if block_type == 0x00000006:  # Enhanced Packet Block
            cap_len = struct.unpack_from('<I', data, pos + 20)[0]
            pkt_data = data[pos + 28: pos + 28 + cap_len]
            packets.append(pkt_data)

        block_len_padded = (block_len + 3) & ~3
        pos += block_len_padded

    return packets


def search_patterns(packets, label):
    """Search for known HID command patterns in packet data."""
    print(f"\n{'='*70}")
    print(f"{label}")
    print(f"{'='*70}")
    print(f"Total packets: {len(packets)}")

    # Patterns to search for
    patterns = {
        '5D_B3 (init)':        bytes([0x5D, 0xB3]),
        '5D_B4 (backlight)':   bytes([0x5D, 0xB4]),
        '5D_B5 (status)':      bytes([0x5D, 0xB5]),
        '5D_C0 (commit)':      bytes([0x5D, 0xC0]),
        '5E_C0 (anime frame)': bytes([0x5E, 0xC0]),
        'SET_REPORT (21 09)':  bytes([0x21, 0x09]),
    }

    for name, pattern in patterns.items():
        hits = []
        for pkt_idx, pkt in enumerate(packets):
            offset = 0
            while True:
                pos = pkt.find(pattern, offset)
                if pos == -1:
                    break
                hits.append((pkt_idx, pos, pkt))
                offset = pos + 1

        print(f"\n  {name}: {len(hits)} hits")
        for hit_idx, (pkt_idx, pos, pkt) in enumerate(hits[:8]):
            # Show context around the match
            ctx_start = max(0, pos - 4)
            ctx_end = min(len(pkt), pos + 40)
            ctx = pkt[ctx_start:ctx_end]
            hex_str = ' '.join(f'{b:02X}' for b in ctx)

            # Mark the pattern position
            marker_offset = pos - ctx_start
            print(f"    [{hit_idx}] pkt={pkt_idx:5d} offset={pos:3d} "
                  f"pktlen={len(pkt):4d}: ...{hex_str}...")

        if len(hits) > 8:
            print(f"    ... and {len(hits)-8} more")

    # Specifically look for Report 0x04 with valid key data
    print(f"\n  Report 0x04 (per-key RGB) search:")
    r04_hits = []
    for pkt_idx, pkt in enumerate(packets):
        for pos in range(len(pkt) - 6):
            if (pkt[pos] == 0x04 and
                1 <= pkt[pos+1] <= 8 and
                pkt[pos+2] in [0x00, 0x01] and
                pos + 3 + pkt[pos+1] * 6 <= len(pkt)):
                # Looks like a valid Report 0x04
                key_count = pkt[pos+1]
                zone = pkt[pos+2]
                # Read key indices
                keys = []
                off = pos + 3
                for k in range(key_count):
                    if off + 1 < len(pkt):
                        key_idx = pkt[off] | (pkt[off+1] << 8)
                        keys.append(key_idx)
                    off += 2
                # Read colors
                colors = []
                for k in range(key_count):
                    if off + 3 < len(pkt):
                        c = pkt[off:off+4]
                        colors.append(c)
                    off += 4

                # Filter: keys should be sequential or in valid range
                if all(0 <= k <= 0x74 for k in keys):
                    r04_hits.append((pkt_idx, pos, zone, keys, colors, pkt))

    print(f"    Found {len(r04_hits)} potential Report 0x04 packets")
    for i, (pkt_idx, pos, zone, keys, colors, pkt) in enumerate(r04_hits[:10]):
        key_str = ','.join(f'0x{k:02X}' for k in keys)
        col_str = ' '.join(f'[{" ".join(f"{b:02X}" for b in c)}]' for c in colors[:3])
        if len(colors) > 3:
            col_str += f' ...+{len(colors)-3}'
        print(f"    [{i}] pkt={pkt_idx:5d} off={pos:3d} zone={zone} "
              f"keys=[{key_str}] colors={col_str}")

    if len(r04_hits) > 10:
        print(f"    ... and {len(r04_hits)-10} more")


def main():
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "captures")
    files = [
        ("keyboard_rgb/keyboard_rgb_aura_sync_browse.pcapng", "Aura Sync Browse"),
        ("keyboard_rgb/keyboard_rgb_static_red.pcapng", "Static Red"),
        ("anime_vision/anime_vision_preset_change.pcapng", "AniMe Vision"),
        ("device_info/baseline_armoury_crate_startup.pcapng", "Baseline Startup"),
    ]

    for relpath, label in files:
        filepath = os.path.join(base, relpath)
        if os.path.exists(filepath):
            packets = extract_packets(filepath)
            search_patterns(packets, f"{label} ({relpath})")


if __name__ == "__main__":
    main()
