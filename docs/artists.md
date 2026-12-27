# Artwork for the lid, the keys and the base light

Everything here is on the page under **For artists**. You don't need the laptop, the simulator shows what the real one would.

## Paint the lid

1. Download **Lid template, SVG**. It is the real lid, 399 mm wide, with 810 diamonds named `led-1` to `led-810`. Each diamond covers the 9 holes that one LED shines through.
2. Fill them in Illustrator, Figma, Inkscape or any vector app. Black is off and white is full brightness. The LEDs are white, so only brightness counts.
3. Export as SVG and keep the ids. In Illustrator pick **Layer Names** for object IDs, in Figma turn on **Include "id" attribute**.
4. Drop the file on the page.

To paint in pixels, use a canvas of 3768 x 2862, or any size with the same proportions, and lay **Lid guide, PNG** over it. Hide the guide before you export. The page sees the size and puts every pixel in its place.

**What reads well**

- The band is 15 LEDs across and 68 along its long edge, at a 35 degree slope. Treat it as a very small screen.
- Strokes need to be 2 LEDs wide. A one LED diagonal breaks up into dots.
- Letters follow the slope. The built-in type is drawn on the band's own grid, columns `along` and rows `across` in the CSV.
- Greys work, 32 levels are visibly different.

## Color the keys, the eye and the base

**Keys, base and eye, SVG** has `key-0` to `key-103`, `base-1` to `base-12` and `eye`, in full color. Same steps. One file can hold lid and keys together if the ids are in it.

[light-map.md](light-map.md) lists which number is which key, and where each base zone sits. In the page, hover a key to see its number and color.

One painted file sets still colors. The next part makes them move.

## Animate the keys, the eye and the base

Select Keys, Eye or Base on the page, then **Import for keys, eye and base**. It takes:

- **A GIF or an image.** It covers the block of keys, cropped to fit. The base takes its colors from the picture's edges and the eye from its average. If the picture has the proportions of the deck, 400 x 290, it is laid over the whole deck one to one instead. **Keyboard guide, PNG** shows where every key and base zone sits, hide it before you export.
- **Several painted templates at once.** Name them `art-1.svg`, `art-2.svg` and so on, select them all, and each one is a frame. The lid can be painted in the same files.
- **JSON**, one color per light and frame, in the order of [light-map.md](light-map.md):

```json
{"name": "Alarm", "eye": {"fps": 2, "frames": [["#ff0000"], ["#000000"]]}}
```

`keys` needs 104 colors per frame, `eye` 1 and `base` 12, up to 1200 frames. Leave out the parts you don't use. **These key lights, JSON** exports what is on the page in a packed form that also loads back.

The result is the **Yours** effect of that layer, so brightness, speed and painted keys still work on it. Save it as a scene to keep it. The laptop plays at most 20 frames a second.

## Animate the lid

- Drop a GIF. It plays at its own speed, up to 300 frames.
- Or paint frame by frame in **Draw**.
- Or generate it. A lid design is a JSON file:

```json
{"name": "My loop", "fps": 20, "n": 2, "data": "base64 of n x 810 bytes"}
```

One byte per LED in `led` order, frame after frame. The lid is linear light: for a grey `g` from 0 to 1, write `round(255 * g * g)`. **This lid design, JSON** exports the current one in this format, and dropping such a file loads it.

## Tables

- **LED positions, CSV**: `led, row, col, x_mm, y_mm, along, across`
- **Key positions, CSV**: `lamp, layer, label, x_mm, y_mm, hid_key_code`, as the laptop itself reports them

Lid positions are measured from the lid's top left corner, seen from behind. Key positions are from the back left corner of the keyboard deck.

## Share it

Send a pull request with your JSON or SVG and a line on how you want to be credited.
