# USB protocol, ROG Strix SCAR 18 G835LX

What the two light controllers in the laptop expect, and where each number came from.
For the keys, the eye and the base start with [keyboard.md](keyboard.md), it has the
short version and the one interface to leave alone. [light-map.md](light-map.md) lists
every light by number.

## The two controllers

Both are USB HID devices from ASUS, vendor 0x0B05.

| Device | Product | Lights | Report |
|--------|---------|--------|--------|
| N-KEY | 0x19B6 | keys, eye, base | 0x5D, on interface 0 |
| ITE 8295 | 0x193B | the 810 LED lid | 0x5E |

The N-KEY device has two interfaces with the same ids. The one to use has report id
0x5D in its descriptor. `/dev/hidraw` numbers change between boots, so look for it,
`find_device()` in `src/beastctl_lights.py` shows how.

Fan profiles, fan curves and the battery limit are not on USB, they go through the
kernel's `asus-wmi` driver. See [fan_profiles.md](fan_profiles.md).

## Before anything lights up

- **Keyboard brightness.** `/sys/class/leds/asus::kbd_backlight/brightness` is a master
  switch. At 0 every color is accepted and nothing shows. Set it from 1 to 3.
- **The handshake.** The N-KEY controller ignores color commands until it has seen the
  text `ASUS Tech.Inc.` and a zero byte, as a feature report on ids 0x5A, 0x5D and 0x5E.
  It reports no error, the colors just don't change. The kernel's `hid-asus` driver sends
  it at boot, and `src/beastctl_kbd_v6.py` sends it again to be safe. A USB capture that
  starts after Armoury Crate has loaded won't show it. I found it in asusctl's source.
- **Leave `hid-asus` attached.** Detaching the driver from interface 0 kills the built-in
  keyboard, and attaching it again did not bring it back. It took a reboot.

## Every light on its own: `5D BC`

This is what beastctl uses for the keys, the eye and the base. Feature reports, 64 bytes
each, padded with zeros.

| Report | Bytes | Then |
|--------|-------|------|
| start | `5D BC` | wait 50 ms |
| keys, 11 reports | `5D BC 00 01 01 01 <first slot> <count> 00` | R G B per slot |
| base | `5D BC 02 01 00 00 00 00 00` | R G B for 12 zones |
| eye | `5D BC 00 01 04 00 00 00 00` | R G B |

- The key slots are one list of 167, 21 per keyboard row, sent 16 at a time. Wide keys
  have more than one slot.
- A color takes effect when its report arrives. Don't send `5D B5` or `5D B4` after it,
  they switch the controller back to one color for everything.
- The base needs `02` in the third byte. With `01`, the zoned form in asusctl's source,
  everything went dark on this laptop.
- The key slots come from asusctl, the base report from g-helper. The order of the base
  zones was checked by eye.

`src/beastctl_kbd_v6.py`, the older script, sends the key reports as output reports with
`write()`. That works too, but it needs 5 ms between reports. At 2 ms some rows kept their
old color.

## One color for everything: `5D B3`

Output reports, 17 bytes, padded with zeros. The keyboard runs the effect by itself.

| Report | Bytes |
|--------|-------|
| color | `5D B3 <zone> <mode> <R> <G> <B> <speed>` |
| set | `5D B5` |
| apply | `5D B4` |

- `mode` is 0 for still, 1 for breathing, 2 for the color cycle. `speed` is 0xEB for
  medium.
- The G835LX ignores `zone`. Any value sets the keys, the eye and the base together.
- `5D B4` also stores the color in the keyboard. It survives a full power off, and stays
  until something else is applied.

## The lid: `5E C0`

Feature reports, 640 bytes each, padded with zeros. A frame is three of them:

| Report | Bytes | Then |
|--------|-------|------|
| page 1 | `5E C0 02 01 00 73 02` | LEDs 1 to 627, one byte each |
| page 2 | `5E C0 02 74 02 73 02` | LEDs 628 to 810 |
| show it | `5E C0 03` | |

- **Order:** row by row from the top left. There are 68 rows. Rows 0 to 27 hold
  `row // 2 + 1` LEDs and rows 28 to 67 hold 15. Odd rows sit half a step to the right.
- **Position:** in pixels of ASUS's 3768 x 2862 lid artwork, an LED is at
  `x = 239.01 + 43.426 * c` and `y = 332.74 + 30.405 * row`, with
  `c = 2 * (first + col) + row % 2`. `first` is 0 for the first 28 rows and
  `(row - 28) // 2` after that. The band slopes 35 degrees, and each LED sits under a 3 x 3
  diamond of holes, 7,290 in total.
- **Drawing letters:** use `u = (c + row) / 2` along the band and `k = (row - c) / 2`
  across it. That gives 15 straight rows, and row k runs from u = k to 67 - k.
- **Brightness:** values are linear light, so square a grey before you send it. Armoury
  Crate sends 32 levels, `255 * (i / 31) ** 2`.
- **Speed:** a frame takes 14.7 ms, about 68 per second. ASUS plays its own animations at
  15.6.
- **Reading back:** a GET_REPORT on 0x5E returns the last report that was written. That is
  how beastctl checks all 810 values.

The packing is ported from asusctl's `rog-anime`. The positions were traced from ASUS's
lid mask and checked against all 7,290 holes.

## What Armoury Crate sends to the keys

If you capture it on Windows you will mostly see reports 0x04 and 0x05 on interface 1.
Those are standard HID LampArray updates:

| Report | Size | Bytes |
|--------|------|-------|
| 0x04 | 51 | count, flags, 8 lamp numbers as 16 bit, 8 colors as R G B intensity |
| 0x05 | 10 | flags, first lamp, last lamp, one color |

Flag 1 on the last report means the frame is complete. beastctl doesn't use them, and
animating through them crashed the keyboard controller here. [keyboard.md](keyboard.md)
has the details.

## Capture your own

If your board behaves differently, a USB capture from Windows is the most useful thing to
attach to an issue.

1. Install Wireshark on Windows and tick USBPcap in its installer.
2. Start the capture before you open Armoury Crate, so the handshake is in it.
3. Change one thing per file, for example only the eye color.
4. Filter with `usb.idVendor == 0x0b05`.

`scripts/capture_helper.ps1` records a timed capture and `tools/capture_analysis/` has
small parsers for the files. A capture holds everything typed on that keyboard while it
ran, so don't type anything private.
