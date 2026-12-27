#!/usr/bin/env python3
"""
Extract the exact RGB command sequence from the Aura Sync capture.
Focuses on the N-KEY device SET_REPORT commands around the Report 0x04 data.
"""

import struct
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

        if block_type == 0x00000006:
            cap_len = struct.unpack_from('<I', data, pos + 20)[0]
            pkt_data = data[pos + 28: pos + 28 + cap_len]
            packets.append(pkt_data)

        block_len_padded = (block_len + 3) & ~3
        pos += block_len_padded

    return packets


def dump_hex(data, max_bytes=80):
    """Hex dump with offsets."""
    lines = []
    for i in range(0, min(len(data), max_bytes), 16):
        hex_part = ' '.join(f'{b:02X}' for b in data[i:i+16])
        lines.append(f"    {i:04X}: {hex_part}")
    return '\n'.join(lines)


def analyze_sequence(packets):
    """Find and dump the complete RGB command sequence."""

    # Find all SET_REPORT packets (21 09 at offset 28)
    set_reports = []
    for pkt_idx, pkt in enumerate(packets):
        if len(pkt) < 36:
            continue
        if pkt[28] == 0x21 and pkt[29] == 0x09:
            bmReqType = pkt[28]
            bRequest = pkt[29]
            wValue = struct.unpack_from('<H', pkt, 30)[0]
            wIndex = struct.unpack_from('<H', pkt, 32)[0]
            wLength = struct.unpack_from('<H', pkt, 34)[0]

            report_type = (wValue >> 8) & 0xFF
            report_id = wValue & 0xFF
            type_name = {1: 'Input', 2: 'Output', 3: 'Feature'}.get(report_type, f'?{report_type}')

            payload = pkt[36:]

            set_reports.append({
                'pkt_idx': pkt_idx,
                'type_name': type_name,
                'report_type': report_type,
                'report_id': report_id,
                'wIndex': wIndex,
                'wLength': wLength,
                'payload': payload,
                'raw_setup': pkt[28:36],
            })

    print(f"Total SET_REPORT commands found: {len(set_reports)}")

    # Filter to N-KEY device reports (Report IDs: 0x01, 0x04, 0x05, 0x5D)
    nkey_ids = {0x01, 0x04, 0x05, 0x5D}
    nkey_reports = [r for r in set_reports if r['report_id'] in nkey_ids]
    print(f"N-KEY relevant reports (IDs 0x01/0x04/0x05/0x5D): {len(nkey_reports)}")

    # Group into sequences (a sequence starts with 0x5D B3 init)
    sequences = []
    current_seq = []
    for r in nkey_reports:
        if r['report_id'] == 0x5D and len(r['payload']) > 0 and r['payload'][0] == 0xB3:
            if current_seq:
                sequences.append(current_seq)
            current_seq = [r]
        else:
            current_seq.append(r)
    if current_seq:
        sequences.append(current_seq)

    print(f"Command sequences found: {len(sequences)}")

    # Dump first 3 complete sequences
    for seq_idx, seq in enumerate(sequences[:3]):
        print(f"\n{'='*60}")
        print(f"SEQUENCE {seq_idx + 1} ({len(seq)} commands)")
        print(f"{'='*60}")

        for cmd_idx, r in enumerate(seq):
            setup_hex = ' '.join(f'{b:02X}' for b in r['raw_setup'])
            print(f"\n  [{cmd_idx+1}] {r['type_name']} Report ID=0x{r['report_id']:02X} "
                  f"wIndex={r['wIndex']} wLength={r['wLength']}")
            print(f"      Setup: {setup_hex}")

            if r['report_id'] == 0x5D:
                cmd = r['payload'][0] if len(r['payload']) > 0 else 0
                cmd_names = {0xB3: 'INIT', 0xB4: 'BACKLIGHT_QUERY', 0xB5: 'STATUS_QUERY', 0xC0: 'COMMIT'}
                print(f"      -> 5D cmd=0x{cmd:02X} ({cmd_names.get(cmd, '?')})")
                data_hex = ' '.join(f'{b:02X}' for b in r['payload'][:20])
                print(f"      Payload: {data_hex}")

            elif r['report_id'] == 0x04:
                if len(r['payload']) >= 3:
                    key_count = r['payload'][0]
                    zone = r['payload'][1]
                    # Parse keys
                    keys = []
                    off = 2
                    for k in range(key_count):
                        if off + 1 < len(r['payload']):
                            key_idx = r['payload'][off] | (r['payload'][off+1] << 8)
                            keys.append(key_idx)
                        off += 2
                    # Parse colors
                    colors = []
                    for k in range(key_count):
                        if off + 3 < len(r['payload']):
                            colors.append(r['payload'][off:off+4])
                        off += 4

                    key_str = ','.join(f'0x{k:02X}' for k in keys)
                    print(f"      -> Report 0x04: count={key_count} zone={zone} keys=[{key_str}]")
                    for ci, c in enumerate(colors):
                        print(f"         key 0x{keys[ci]:02X}: [{c[0]:02X} {c[1]:02X} {c[2]:02X} {c[3]:02X}]")

                full_hex = ' '.join(f'{b:02X}' for b in r['payload'][:51])
                print(f"      Raw: {full_hex}")

            elif r['report_id'] == 0x05:
                data_hex = ' '.join(f'{b:02X}' for b in r['payload'][:10])
                print(f"      -> Report 0x05 config: {data_hex}")

            elif r['report_id'] == 0x01:
                data_hex = ' '.join(f'{b:02X}' for b in r['payload'][:4])
                print(f"      -> Report 0x01 wake: {data_hex}")


def main():
    filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "captures", "keyboard_rgb/keyboard_rgb_aura_sync_browse.pcapng")
    print(f"Parsing: {filepath}\n")
    packets = extract_packets(filepath)
    print(f"Total packets in capture: {len(packets)}")
    analyze_sequence(packets)


if __name__ == "__main__":
    main()
