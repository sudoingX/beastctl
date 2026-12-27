# beastctl

A light control room for the 2025 ASUS ROG Strix SCAR 18 on Linux. From your browser it drives the 810 LED AniMe lid, all 104 keys, the ROG eye and the 12 zone base light, each with its own animation, next to an exact simulator of the whole laptop.

![beastctl in the browser: SUDO on the lid, a rainbow on the keys and the base light](docs/images/beastctl.jpg)

**[Try the simulator in your browser](https://sudoingx.github.io/beastctl/)**, no laptop needed.

ASUS doesn't make Armoury Crate for Linux, so I built this for my own laptop. It covers AniMe Vision, per-key RGB and the Aura lights, and it needs nothing but Python.

The simulator draws the same bytes the laptop gets. On my G835LX I wrote every built-in lid design to the lid, read it back out of the LED controller and compared all 810 values, and they matched. The keys, the eye and the base can't be read back, so those were checked by eye, in groups of keys and zone by corner.

## What works

| Light | How | Speed |
|-------|-----|-------|
| Lid, 810 white LEDs | every LED on its own | up to 60 fps |
| 104 keys | every key on its own | 20 fps |
| Eye | its own color | 20 fps |
| Base | 12 zones | 20 fps |

You can type on the keyboard while it animates, and key presses can light up too. The USB details, and the one interface that crashes the keyboard if you animate through it, are in [docs/keyboard.md](docs/keyboard.md).

## Supported laptops

| Board | Laptop | State |
|-------|--------|-------|
| G835LX | ROG Strix SCAR 18 (2025) | tested |
| other G835 | ROG Strix SCAR 18 (2025) | should work, same lid and keyboard |
| G635 | ROG Strix SCAR 16 (2025) | lid should work, same LED map in asusctl and g-helper, untested here. Keys, eye and base are off |
| G815, G615 | ROG Strix G18 and G16 (2025) | only if yours has the lid matrix, untested |

Check yours with `cat /sys/class/dmi/id/board_name`. Other ASUS laptops use the same lid controller with a different LED layout, so beastctl leaves their lids alone. The [simulator](https://sudoingx.github.io/beastctl/) runs anywhere.

If you try one of the untested boards, open an issue and say whether **Check the lid > Edges** matches what you see.

## Install

You need Python 3.9 or newer, nothing else.

```bash
git clone https://github.com/sudoingX/beastctl
cd beastctl
./install.sh
```

Then open http://localhost:7107. It runs as your user, starts with the laptop, and only answers on this computer. It asks for sudo once, to add a udev rule, if your user can't open the controllers yet.

| Option | What it does |
|--------|--------------|
| `--react` | let key presses light the keys, see below |
| `--tailnet` | also serve it on your Tailscale address, for example from your phone. There is no login, so any device on your tailnet can drive the lights |
| `--boot` | also set the fan profile and one keyboard color at boot, [details](docs/boot_service.md) |
| `--keyboard=shared` | one color for keys, eye and base, for boards where the full version is untested |
| `--keyboard=off` | leave the keyboard alone |
| `--remove` | uninstall, your saved designs stay |

Each run replaces the options from the last one, so give all the ones you want together.

To try it without installing, run `python3 app/server.py`. To use only the simulator, open `app/web/index.html`.

## Use it

![The control room, with scenes on the left and the controls on the right](docs/images/control-room.png)

- **Scenes** set the whole laptop at once. **Lights** on the right turns each layer on or off and picks its effect.
- **Show on laptop** sends it to the real thing, and from then on the laptop follows what you do. Keys, eye and base play their own effects at the same time.
- **Text** writes your name on the lid, still, scrolling or glitching.
- **Draw** paints the lid one LED at a time, with frames for animation.
- **Image** takes a picture, a GIF or a painted template.
- **Merge** joins lid designs into one loop.
- **Import** puts your own GIF or animation on the keys, the eye and the base.

Designs and scenes you save go in `~/.local/share/beastctl`.

ASUS's own animations are not included. `python3 app/tools/build_asus_presets.py` fetches the four factory ones from ASUS's site and converts them for your own use. It needs numpy, Pillow and ffmpeg.

## Next to asusctl

[asusctl](https://github.com/OpenGamingCollective/asusctl) handles fan curves, the battery limit and GPU switching on ASUS laptops, and it has keyboard effects and lid animations of its own. beastctl is only for the lights: you see the whole laptop in the simulator, draw on it, and give the keys, the eye and each base zone their own animation.

Both write to the same light controllers, so let one of them have the lights at a time. I don't run asusctl on this laptop, so using the two together is untested.

## Key presses and privacy

A normal install can't read your keyboard. The udev rule gives beastctl write access to it, which is enough for the lights.

Key press effects need to read it, so they are a separate choice, `./install.sh --react`. A press is turned into a light on the laptop and forgotten about a second later. It is never saved, logged or sent to the page or the network. Run `./install.sh` without it to take the permission away again.

If you installed beastctl before December 2026, run `./install.sh` once. The old udev rule let every user on the machine read the keyboard, and the installer replaces it.

## For artists

Download the template from the page, paint it in any vector app and drop it back. Every LED and every key is its own named shape. [docs/artists.md](docs/artists.md) has the details and the file formats, and [docs/light-map.md](docs/light-map.md) lists every key and light by number.

## Command line

The older scripts still work without the control room:

```bash
source beastctl.aliases.sh
kbd-color FF8800        # keyboard, eye and base in one color
anime-text HELLO        # text on the lid
anime-ripple            # animate the lid until anime-stop
mode-quiet              # fan profile, also mode-balanced and mode-performance
```

## How it's built

- `app/server.py` plays clips on the lid and serves the page. Python standard library only.
- `app/web/` is the page: plain JavaScript, no build step. `geometry.js` holds every LED and key position, `designs.js` the lid designs, `lights.js` the colors and scenes.
- `src/` has the drivers.
- `docs/protocol.md` is the USB protocol, with where each number came from.

Run the tests with `python3 -m unittest discover tests`, they never touch hardware.

A new lid design is one function in `designs.js`, and a scene is one line in `lights.js`. Pull requests with either are welcome.

## Credits

The lid packing and the key map come from [asusctl](https://github.com/OpenGamingCollective/asusctl). The base light report comes from [g-helper](https://github.com/seerge/g-helper), which also has the same lid map, and that's how I checked mine.

Licensed under [MPL-2.0](LICENSE), the same as asusctl. Not affiliated with ASUS. ROG, AniMe and SCAR are their trademarks.
