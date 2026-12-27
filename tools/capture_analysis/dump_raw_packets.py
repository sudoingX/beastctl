#!/usr/bin/env python3
"""
Dump raw packet bytes from pcapng to understand USBPcap header format.
"""

import os
import struct
import sys


def parse_pcapng(filepath):
    """Parse pcapng and dump raw packet data."""
    with open(filepath, 'rb') as f:
        data = f.read()

    pos = 0
    pkt_num = 0
    link_type = None

    while pos < len(data) - 8:
        block_type = struct.unpack_from('<I', data, pos)[0]
        block_len = struct.unpack_from('<I', data, pos + 4)[0]

        if block_len < 12 or pos + block_len > len(data):
            break

        if block_type == 0x0A0D0D0A:  # Section Header Block
            print(f"Section Header Block at offset {pos}")

        elif block_type == 0x00000001:  # Interface Description Block
            link_type = struct.unpack_from('<H', data, pos + 8)[0]
            print(f"Interface Description Block: link_type={link_type} (249=USBPcap)")

        elif block_type == 0x00000006:  # Enhanced Packet Block
            cap_len = struct.unpack_from('<I', data, pos + 20)[0]
            pkt_data = data[pos + 28: pos + 28 + cap_len]
            pkt_num += 1

            if pkt_num <= 5 or pkt_num in [10, 20, 50, 100]:
                print(f"\n--- Packet {pkt_num} (len={cap_len}) ---")
                # Dump first 64 bytes as hex
                for row_start in range(0, min(len(pkt_data), 80), 16):
                    hex_part = ' '.join(f'{b:02X}' for b in pkt_data[row_start:row_start+16])
                    ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in pkt_data[row_start:row_start+16])
                    print(f"  {row_start:04X}: {hex_part:<48s} {ascii_part}")

            # Look for packets containing 0x5D or 0x04 report IDs in the data
            if pkt_num <= 200:
                # Search for potential HID data patterns
                for offset in range(0, min(len(pkt_data), 64)):
                    # Look for 5D B3 pattern (init command)
                    if offset + 1 < len(pkt_data) and pkt_data[offset] == 0x5D and pkt_data[offset+1] == 0xB3:
                        if pkt_num > 5:
                            print(f"\n--- Packet {pkt_num} (len={cap_len}) FOUND 5D B3 at offset {offset} ---")
                            for row_start in range(0, min(len(pkt_data), 96), 16):
                                hex_part = ' '.join(f'{b:02X}' for b in pkt_data[row_start:row_start+16])
                                print(f"  {row_start:04X}: {hex_part}")
                        break
                    # Look for Report 0x04 with key data
                    if offset + 2 < len(pkt_data) and pkt_data[offset] == 0x04 and 1 <= pkt_data[offset+1] <= 8 and pkt_data[offset+2] in [0, 1]:
                        if pkt_num > 5:
                            print(f"\n--- Packet {pkt_num} (len={cap_len}) FOUND 04 xx pattern at offset {offset} ---")
                            for row_start in range(0, min(len(pkt_data), 96), 16):
                                hex_part = ' '.join(f'{b:02X}' for b in pkt_data[row_start:row_start+16])
                                print(f"  {row_start:04X}: {hex_part}")
                        break

        block_len_padded = (block_len + 3) & ~3
        pos += block_len_padded

    print(f"\nTotal packets: {pkt_num}")


if __name__ == "__main__":
    filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "captures", "keyboard_rgb/keyboard_rgb_aura_sync_browse.pcapng")
    print(f"Parsing: {filepath}\n")
    parse_pcapng(filepath)
