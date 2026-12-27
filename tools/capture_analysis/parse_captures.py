#!/usr/bin/env python3
"""
Parse USB pcapng captures to extract exact HID report data.
Compares what Armoury Crate actually sent vs what our scripts send.
"""

import os
import struct
import sys


def parse_pcapng_blocks(filepath):
    """Minimal pcapng parser, extracts enhanced packet blocks."""
    packets = []
    with open(filepath, 'rb') as f:
        data = f.read()

    pos = 0
    current_link_type = None

    while pos < len(data) - 8:
        block_type = struct.unpack_from('<I', data, pos)[0]
        block_len = struct.unpack_from('<I', data, pos + 4)[0]

        if block_len < 12 or pos + block_len > len(data):
            break

        if block_type == 0x00000001:  # Interface Description Block
            current_link_type = struct.unpack_from('<H', data, pos + 8)[0]

        elif block_type == 0x00000006:  # Enhanced Packet Block
            iface_id = struct.unpack_from('<I', data, pos + 8)[0]
            ts_hi = struct.unpack_from('<I', data, pos + 12)[0]
            ts_lo = struct.unpack_from('<I', data, pos + 16)[0]
            cap_len = struct.unpack_from('<I', data, pos + 20)[0]
            orig_len = struct.unpack_from('<I', data, pos + 24)[0]
            pkt_data = data[pos + 28: pos + 28 + cap_len]
            packets.append(pkt_data)

        # Advance to next block (block_len is padded to 4 bytes)
        block_len_padded = (block_len + 3) & ~3
        pos += block_len_padded

    return packets


def parse_usb_header(pkt):
    """Parse USBPcap pseudo-header."""
    if len(pkt) < 27:
        return None, None

    # USBPcap header
    header_len = struct.unpack_from('<H', pkt, 0)[0]
    irp_id = struct.unpack_from('<Q', pkt, 2)[0]
    status = struct.unpack_from('<i', pkt, 10)[0]
    function = struct.unpack_from('<H', pkt, 14)[0]
    info = pkt[16]  # direction: 0=out, 1=in
    bus = struct.unpack_from('<H', pkt, 17)[0]
    device = struct.unpack_from('<H', pkt, 19)[0]
    endpoint = pkt[21]
    transfer_type = pkt[22]  # 0=iso, 1=interrupt, 2=control, 3=bulk

    payload = pkt[header_len:]

    return {
        'header_len': header_len,
        'irp_id': irp_id,
        'function': function,
        'direction': 'OUT' if info == 0 else 'IN',
        'device': device,
        'endpoint': endpoint,
        'transfer_type': transfer_type,
        'status': status,
    }, payload


def parse_setup_packet(pkt, header_len):
    """Parse USB setup packet from control transfer."""
    # Setup data starts at offset 23 in USBPcap for control transfers
    # But the exact offset depends on the header length
    setup_offset = 23
    if len(pkt) < setup_offset + 8:
        return None

    bmRequestType = pkt[setup_offset]
    bRequest = pkt[setup_offset + 1]
    wValue = struct.unpack_from('<H', pkt, setup_offset + 2)[0]
    wIndex = struct.unpack_from('<H', pkt, setup_offset + 4)[0]
    wLength = struct.unpack_from('<H', pkt, setup_offset + 6)[0]

    return {
        'bmRequestType': bmRequestType,
        'bRequest': bRequest,
        'wValue': wValue,
        'wIndex': wIndex,
        'wLength': wLength,
    }


def analyze_capture(filepath, label):
    """Analyze a pcapng capture file for HID SET_REPORT commands."""
    print(f"\n{'='*70}")
    print(f"Capture: {label}")
    print(f"File: {filepath}")
    print(f"{'='*70}")

    packets = parse_pcapng_blocks(filepath)
    print(f"Total packets: {len(packets)}")

    set_report_count = 0
    for i, pkt in enumerate(packets):
        hdr, payload = parse_usb_header(pkt)
        if hdr is None:
            continue

        # Only interested in outgoing control transfers
        if hdr['direction'] != 'OUT' or hdr['transfer_type'] != 2:
            continue

        setup = parse_setup_packet(pkt, hdr['header_len'])
        if setup is None:
            continue

        # SET_REPORT = bRequest 0x09, bmRequestType 0x21
        if setup['bRequest'] != 0x09 or setup['bmRequestType'] != 0x21:
            continue

        report_type = (setup['wValue'] >> 8) & 0xFF
        report_id = setup['wValue'] & 0xFF
        windex = setup['wIndex']
        wlength = setup['wLength']

        type_name = {1: 'Input', 2: 'Output', 3: 'Feature'}.get(report_type, f'?{report_type}')

        # Get the actual report data from payload
        report_data = payload[:min(len(payload), 64)]
        hex_data = ' '.join(f'{b:02X}' for b in report_data[:32])
        if len(report_data) > 32:
            hex_data += ' ...'

        set_report_count += 1
        print(f"\n  [{set_report_count:3d}] SET_REPORT {type_name} ID=0x{report_id:02X} "
              f"wIndex={windex} wLength={wlength}")
        print(f"       Data[{len(report_data)}]: {hex_data}")

        # Decode known report types
        if report_id == 0x5D and len(report_data) >= 2:
            cmd = report_data[0] if len(report_data) > 0 else 0
            # Note: report data might not include report ID depending on capture
            print(f"       -> Keyboard control cmd=0x{report_data[1] if len(report_data) > 1 else report_data[0]:02X}")

        elif report_id == 0x04 and len(report_data) >= 3:
            if report_data[0] == 0x04:
                key_count = report_data[1]
                zone = report_data[2]
                print(f"       -> Per-key RGB: {key_count} keys, zone {zone}")

    print(f"\nTotal SET_REPORT commands: {set_report_count}")


def main():
    import os
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "captures")

    captures = [
        (f"{base}/keyboard_rgb/keyboard_rgb_aura_sync_browse.pcapng",
         "Aura Sync Browse (has Report 0x04 data)"),
        (f"{base}/keyboard_rgb/keyboard_rgb_static_red.pcapng",
         "Static Red"),
        (f"{base}/keyboard_rgb/keyboard_rgb_blue_to_red.pcapng",
         "Blue to Red"),
        (f"{base}/anime_vision/anime_vision_preset_change.pcapng",
         "AniMe Vision Preset Change"),
        (f"{base}/device_info/baseline_armoury_crate_startup.pcapng",
         "Baseline Armoury Crate Startup"),
    ]

    for filepath, label in captures:
        if os.path.exists(filepath):
            analyze_capture(filepath, label)
        else:
            print(f"\nSkipping (not found): {filepath}")


if __name__ == "__main__":
    main()
