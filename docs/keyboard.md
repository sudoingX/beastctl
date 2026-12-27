# Keys, eye and base light

How the 117 lights around the keyboard are driven, and which of the two interfaces
to leave alone. Worked out on a G835LX, firmware 3.18, on Dec 25, 2026. The driver
is `src/beastctl_lights.py`.

## Lamps

The laptop numbers its own lights, and beastctl uses the same numbers:

| Lamps | What |
|-------|------|
| 0-103 | keys, numpad Enter included |
| 104 | the eye, the ROG logo on the lid |
| 105-116 | base light, 12 zones, 3 at each corner |

`g835lx-lamps.json` has every position in mm and the HID key codes, read from the
hardware.

## What works: `5D BC`

Interface 0 of the N-KEY device (0B05:19B6), the one with report id 0x5D. Feature
reports, 64 bytes each.

| Report | Bytes |
|--------|-------|
| start, once | `5D BC 00`, then wait 50 ms |
| keys, 11 times | `5D BC 00 01 01 01 <first slot> <count> 00`, then R G B per slot |
| base | `5D BC 02 01 00 00 00 00 00`, then R G B for 12 zones |
| eye | `5D BC 00 01 04 00 00 00 00`, then R G B |

- Key slots are a matrix of 21 per row, every one is listed in
  [light-map.md](light-map.md). On the G835LX the arrows sit at 121 (up) and 141, 142, 143 (left, down, right).
- The base zones run clockwise from the front right corner.
- A full frame takes 33 ms, so about 29 fps at most. beastctl runs 20 and only sends
  the reports that changed.
- More than 20,000 reports in a row went through with no error and no USB reset, and
  typing on the same keyboard at the same time felt normal.
- A still picture stays on without being resent.

The base report comes from g-helper's G835 branch.

## What to leave alone: LampArray

Interface 1 is a standard HID LampArray (usage page 0x59), the protocol behind
Windows Dynamic Lighting. Reading the lamp list from it is safe. Animating through it
is not:

- The controller stops answering (EPROTO) after about 5 updates at 4 or 5 per second,
  no matter if an update is 3 reports or 15.
- If the hidraw node stays open while that happens, Linux resets the USB device about
  once a second until the program closes it. After about 40 such resets the built-in
  keyboard was gone, and only a full power off brought it back.
- Keeping this node open was also enough to set off the resets while colors were
  being changed through interface 0.
- Report 0x06 can not be read, asking for it stalls the controller.

Still colors through it did work, one short open per change. beastctl does not use it.

## The simple method: `5D B3`

One color for everything, still, breathing or cycling, run by the keyboard itself. It
is stored in the keyboard and survives a power off. `--keyboard=shared` and the
`kbd-color` alias use it.

## Key presses

With `--react`, `src/beastctl_keys.py` reads report 0x01 from interface 0: a byte of
modifiers, a gap, 30 key codes, then a bitmap. New presses become lamp numbers and
nothing else leaves that file. Without `--react` the udev rule sets the node to 0200,
write only. The light reports work on a write-only handle, and reading is refused.

## If something goes wrong

The server closes the device after an error and waits. Three errors in five minutes
stop it until the next reboot. To test on another laptop, plug in a USB keyboard and
keep `journalctl -kf | grep usb` open.
