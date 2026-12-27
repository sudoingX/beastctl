#!/usr/bin/env python3
"""
beastctl control room: serves the page and drives the laptop's lights.

    python3 app/server.py               this computer only, http://localhost:7107
    python3 app/server.py --tailnet     also on your Tailscale address

Lid      The page builds a clip as raw LED bytes (810 per frame), draws those
         bytes, and posts the same bytes here. Simulator and hardware can not
         drift apart. Playback lives here, so closing the tab does not stop it.
Keys, eye, base
         The page bakes each layer into a loop of colors, draws that loop, and
         posts it here to be played on the laptop, 20 frames a second.

Stdlib only. Pillow is used if present, for importing GIFs.
"""

import argparse
import base64
import collections
import fcntl
import io
import json
import math
import mimetypes
import os
import re
import socket
import subprocess
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import beastctl_anime as anime  # noqa: E402  (the lid driver)
import beastctl_keys as keys  # noqa: E402  (key press effects, only with --react)
import beastctl_lights as lights  # noqa: E402  (keys, eye and base)

WEB = HERE / "web"
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "beastctl"
FOLDERS = {"asus": DATA / "asus", "designs": DATA / "designs", "scenes": DATA / "scenes"}
LEDS, PANE = anime.G835L_LED_LEN, anime.PANE_LEN        # 810, 627
PARTS = {"keys": 104, "eye": 1, "base": 12}              # lamps per layer, in lamp order
LIGHT_FRAMES = 1200                                     # same limit as web/lights.js
SPOTS = {i: (r["x"], r["y"]) for i, r in enumerate(json.loads(
    (HERE.parent / "docs" / "g835lx-lamps.json").read_text())["lamps"][:104])}
# Key press effects: seconds they last. The math is the same in web/lights.js.
REACT = {"fade": 0.7, "ripple": 1.1, "glow": 0.9}
MAX_FRAMES = 6000                                       # same limit as web/designs.js
MAX_FPS = 60                                            # the lid tops out near 68
RIPPLE = "beastctl_anime.py (beast-on or the boot ripple) has the lid. Run anime-stop in a terminal first."

# Boards with the 810 LED lid. Only the first was tested by us, the others use
# the same map in g-helper and asusctl.
BOARDS = {"G835": "ROG Strix SCAR 18 (2025)", "G635": "ROG Strix SCAR 16 (2025)",
          "G815": "ROG Strix G18 (2025)", "G615": "ROG Strix G16 (2025)"}


def dmi(name):
    try:
        return Path(f"/sys/class/dmi/id/{name}").read_text().strip()
    except OSError:
        return ""


def model(force=False):
    board = dmi("board_name").upper()
    name = next((v for k, v in BOARDS.items() if board.startswith(k)), None)
    return {"board": board, "name": name or dmi("product_family") or "this computer",
            "lid": bool(name) or force, "tested": board.startswith("G835LX")}


def feature_get(length):
    return (3 << 30) | (length << 16) | (0x48 << 8) | 0x07


def other_writers():
    """PIDs of beastctl_anime.py streams (beast-on, boot ripple)."""
    found = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if any(a.endswith(b"beastctl_anime.py") for a in argv) and b"python" in argv[0]:
            found.append(int(pid))
    return found


class Lid:
    """Owns the lid's hidraw handle and the playback thread."""

    def __init__(self, supported):
        self.supported = supported
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.fd = self.clip = self.error = None
        self.start = self.rate = 0.0
        threading.Thread(target=self._run, daemon=True).start()

    def device(self):
        return anime.find_ite_hidraw() if self.supported else None

    def _open(self):
        if self.fd is None:
            path = self.device()
            if not path:
                raise OSError("no 810 LED lid on this computer")
            self.fd = os.open(path, os.O_RDWR)
        return self.fd

    def _close(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None

    def play(self, name, fps, data):
        with self.lock:
            self._open()
            self.clip = {"name": name, "fps": fps, "n": len(data) // LEDS,
                         "data": data, "crc": zlib.crc32(data)}
            self.start = time.monotonic()
            self.error = None
        self.wake.set()

    def stop(self):
        with self.lock:
            playing, self.clip = self.clip, None
            if playing or (self.device() and not other_writers()):
                anime.send_frame(self._open(), bytes(LEDS))
        self.wake.set()

    def state(self):
        with self.lock:
            if self.error == RIPPLE and not other_writers():
                self.error = None
            out = {"device": self.device(), "error": self.error, "playing": None,
                   "rate": round(self.rate, 1)}
            if self.clip:
                out["playing"] = {k: self.clip[k] for k in ("name", "fps", "n", "crc")}
                out["playing"]["elapsed"] = time.monotonic() - self.start
            return out

    def verify(self):
        """Write the current frame, read both panes back out of the controller
        and compare. Shows what the LED controller holds, not just what was sent."""
        with self.lock:
            c = self.clip
            if not c:
                return None
            i = int((time.monotonic() - self.start) * c["fps"]) % c["n"]
            frame = c["data"][i * LEDS:(i + 1) * LEDS]
            fd, got = self._open(), b""
            for prefix, part in ((anime.USB_PREFIX1, frame[:PANE]),
                                 (anime.USB_PREFIX2, frame[PANE:])):
                pkt = bytearray(anime.REPORT_SIZE)
                pkt[:7] = prefix
                pkt[7:7 + len(part)] = part
                anime.send_feature_report(fd, bytes(pkt))
                back = bytearray(anime.REPORT_SIZE)
                back[0] = 0x5E
                fcntl.ioctl(fd, feature_get(len(back)), back)
                if bytes(back[:7]) == prefix:
                    got += bytes(back[7:7 + len(part)])
            commit = bytearray(anime.REPORT_SIZE)
            commit[:7] = anime.COMMIT_PREFIX
            anime.send_feature_report(fd, bytes(commit))
            same = sum(a == b for a, b in zip(got, frame)) if len(got) == LEDS else 0
            return {"match": same, "leds": LEDS, "frame": i}

    def _run(self):
        last, checked, tick, count = None, 0.0, time.monotonic(), 0
        while True:
            with self.lock:
                clip, start = self.clip, self.start
            if clip is None:
                last, self.rate = None, 0.0
                self.wake.wait()
                self.wake.clear()
                continue
            now = time.monotonic()
            if now - checked > 2:
                checked = now
                if other_writers():
                    with self.lock:
                        self.clip, self.error = None, RIPPLE
                    continue
            idx = int((now - start) * clip["fps"])
            key = (id(clip), idx if clip["n"] > 1 else int((now - start) / 2))
            if key != last:
                i = idx % clip["n"]
                try:
                    with self.lock:
                        if self.clip is not clip:       # stopped or replaced meanwhile
                            continue
                        anime.send_frame(self._open(), clip["data"][i * LEDS:(i + 1) * LEDS])
                        self.error = None
                except OSError as e:                    # unplugged, or resume from suspend
                    self.error = str(e)
                    self._close()
                    time.sleep(1)
                last = key
                count += 1
            if now - tick >= 2:
                self.rate, count, tick = count / (now - tick), 0, now
            due = start + (idx + 1) / clip["fps"] if clip["n"] > 1 else now + 0.25
            self.wake.wait(max(0.001, min(due - time.monotonic(), 0.25)))
            self.wake.clear()


def react(fx, dist, age):
    """How strongly a press lights a key dist mm away, age seconds later. 0 to 1."""
    life = REACT[fx]
    if not 0 <= age < life:
        return 0.0
    if fx == "fade":
        return (1 - age / life) ** 1.4 if dist < 1 else 0.0
    if fx == "glow":
        return math.exp(-(dist / 26) ** 2) * (1 - age / life) ** 1.4
    return max(0.0, 1 - abs(dist - age * 260) / 17) * (1 - age / life)


class Deck:
    """Keys, the eye and the base light.

    live    every lamp on its own, animated. Tested on the G835LX.
    shared  one color for all three, still, breathing or cycling, run by the
            keyboard itself. For boards where live is unknown.

    An error closes the device and pauses. Three within five minutes trip the
    breaker: nothing more is written until the machine has rebooted.
    """

    FPS = 20
    REFRESH = 5.0               # resend a still picture this often, in case something else changed it
    PAUSE = 5.0
    STRIKES, WINDOW = 3, 300
    SETTLE, GAP = 0.6, 3.0      # shared mode: wait for the choice to stand still, then rest
    HELLO = b"ASUS Tech.Inc.\0"

    def __init__(self, mode="off", listen=False):
        self.mode = mode
        self.react = None           # (effect, rgb) for key presses, or None
        self.hits = collections.deque(maxlen=12)    # (lamp, when), gone after a second
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.look = None            # what the page wants, opaque to us, for other tabs
        self.rev = 0
        self.layers = self.shared = None
        self.on = False
        self.start = time.monotonic()
        self.error = None
        self.errors = []
        self.rate = 0.0
        self.trip_file = DATA / "keyboard-tripped"
        self.boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        if self.trip_file.exists() and self.trip_file.read_text().strip() == self.boot:
            self.error = "The keyboard controller kept failing earlier. Its lights stay paused until you reboot."
        run = {"live": self._live, "shared": self._shared}.get(mode)
        if run:
            threading.Thread(target=run, daemon=True).start()
        self.presses = keys.Presses(self.press) if listen and mode == "live" else None

    def state(self):
        up = self.mode != "off" and not self.error and bool(lights.find_device())
        return {"mode": self.mode if up else "off", "error": self.error, "rev": self.rev,
                "rate": round(self.rate, 1), "elapsed": time.monotonic() - self.start if self.on else None,
                "react": self.presses.state if self.presses else "off"}

    def press(self, lamp):
        if self.react and self.on:
            self.hits.append((lamp, time.monotonic()))
            self.wake.set()

    def set(self, look, layers, shared=None, react=None):
        """layers: {name: (frames, fps, bytes)}. shared: (rgb, effect), where
        effect is 0 still, 1 breathing, 2 color cycle."""
        with self.lock:
            self.look, self.rev = look, self.rev + 1
            self.layers, self.shared, self.on, self.react = layers, shared, True, react
            self.start = time.monotonic()
        self.wake.set()

    def release(self):
        """All three dark."""
        with self.lock:
            self.layers = {k: (1, 1.0, bytes(3 * n)) for k, n in PARTS.items()}
            self.shared, self.on, self.react = (b"\0\0\0", 0), False, None
        self.wake.set()

    def frame(self, t):
        """All 117 lamps, t seconds into the loops."""
        return b"".join(data[(i := int(t * fps + 1e-6) % n) * 3 * lamps:(i + 1) * 3 * lamps]
                        for (n, fps, data), lamps in ((self.layers[k], c) for k, c in PARTS.items()))

    def pressed(self, frame, now):
        """The frame with recent key presses drawn over the keys."""
        fx, rgb = self.react
        while self.hits and now - self.hits[0][1] > REACT[fx]:
            self.hits.popleft()
        if not self.hits:
            return frame
        out = bytearray(frame)
        hits = [(SPOTS[lamp], now - when) for lamp, when in list(self.hits)]
        for i, (x, y) in SPOTS.items():
            k = min(1.0, max(react(fx, math.hypot(x - hx, y - hy), age) for (hx, hy), age in hits))
            if k > 0:
                for c in range(3):
                    out[3 * i + c] = round(out[3 * i + c] * (1 - k) + rgb[c] * k)
        return bytes(out)

    def _failed(self, e):
        now = time.monotonic()
        self.errors = [x for x in self.errors if now - x < self.WINDOW] + [now]
        if len(self.errors) >= self.STRIKES:
            self.error = f"The keyboard controller keeps failing ({e.strerror or e}). Its lights are paused until you reboot."
            DATA.mkdir(parents=True, exist_ok=True)
            self.trip_file.write_text(self.boot)
        else:
            time.sleep(self.PAUSE)

    def _live(self):
        dev, last, full_at, slept = lights.Lights(), None, 0.0, None
        tick, count = time.monotonic(), 0
        while not self.error:
            with self.lock:
                now = time.monotonic()
                frame = self.layers and self.frame(now - self.start)
                moving = self.layers and any(n > 1 for n, _, _ in self.layers.values())
                if frame and self.react:
                    frame = self.pressed(frame, now)
                    moving = moving or bool(self.hits)
            if frame is None:
                self.wake.wait()
                self.wake.clear()
                continue
            if dev.fd is None and not lights.find_device():
                self.wake.wait(1.0)             # not there yet at boot. Waiting is not a failure
                self.wake.clear()
                continue
            try:
                # Boot time runs on during suspend, monotonic time does not. After
                # a resume the controller has to be put back in this mode.
                asleep = time.clock_gettime(time.CLOCK_BOOTTIME) - now
                if dev.fd is None:
                    dev.open()
                elif slept is not None and asleep - slept > 1:
                    dev.start()
                    last = None
                slept = asleep
                full = last is None or now - full_at > self.REFRESH
                if full or frame != last:
                    dev.show(frame, full)
                    last, count = frame, count + 1
                    full_at = now if full else full_at
            except OSError as e:
                dev.close()
                last = None
                self._failed(e)
                continue
            if now - tick >= 2:
                self.rate, count, tick = count / (now - tick), 0, now
            self.wake.wait(max(0.004, 1 / self.FPS - (time.monotonic() - now)) if moving else 1.0)
            self.wake.clear()
        dev.close()

    @classmethod
    def shared_reports(cls, rgb, effect):
        """The older whole-keyboard method, same bytes as src/beastctl_kbd_v6.py:
        hello on three report ids, color and effect, set, apply."""
        pad = lambda b: b + bytes(17 - len(b))      # noqa: E731
        return ([("feature", bytes([i]) + cls.HELLO) for i in (0x5A, 0x5D, 0x5E)]
                + [("output", pad(bytes([0x5D, 0xB3, 0, effect]) + rgb + b"\xeb")),
                   ("output", pad(b"\x5d\xb5")), ("output", pad(b"\x5d\xb4"))])

    def _shared(self):
        sent = None
        while not self.error:
            self.wake.wait()
            while True:                         # let sliders and color pickers settle
                self.wake.clear()
                if not self.wake.wait(self.SETTLE):
                    break
            want = self.shared
            path = lights.find_device()
            if want is None or want == sent or not path:
                continue
            try:
                fd = os.open(path, os.O_WRONLY)
                try:
                    for kind, r in self.shared_reports(*want):
                        if kind == "feature":
                            anime.send_feature_report(fd, r)
                        else:
                            os.write(fd, r)
                        time.sleep(0.01)
                finally:
                    os.close(fd)
                sent = want
            except OSError as e:
                self._failed(e)
                self.wake.set()
            time.sleep(self.GAP)


def read_layers(j):
    """The layers in a posted look, checked."""
    out = {}
    for name, lamps in PARTS.items():
        n, fps, data = int(j[name]["n"]), float(j[name]["fps"]), base64.b64decode(j[name]["data"])
        if not 1 <= n <= LIGHT_FRAMES or not 0 < fps <= 60 or len(data) != n * lamps * 3:
            raise ValueError(f"bad {name} layer")
        out[name] = (n, fps, data)
    return out


def read_react(look):
    """The key press effect in a look: (effect, rgb), or None."""
    p = look["layers"]["keys"]
    r = p.get("react") or {}
    if not p["on"] or r.get("fx") not in REACT:
        return None
    return r["fx"], bytes.fromhex(r["color"].lstrip("#"))[:3].ljust(3, b"\0")


def shared_from(look):
    """One color for keys, eye and base out of a whole look: the keys' if they are
    on, else the base's, else the eye's. The page sends this itself, this is for
    tabs that were open before it learned to."""
    for part in ("keys", "base", "eye"):
        p = look["layers"][part]
        if p["on"]:
            rgb = bytes(round(v * p["level"] / 100) for v in bytes.fromhex(p["a"].lstrip("#")))
            effect = {"cycle": 2, "rainbow": 2, "breathe": 1, "heartbeat": 1}.get(p["fx"], 0)
            return {"color": rgb.hex(), "effect": effect}
    return {"color": "000000", "effect": 0}


def page_version():
    """Changes when any page file does, so open tabs know to reload."""
    return max(int(f.stat().st_mtime) for f in WEB.iterdir())


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "untitled"


def decode_image(blob, color=False):
    """Image or GIF to grey or RGB frames, longest side 1024 for stills, 256 for GIFs."""
    from PIL import Image, ImageSequence
    im = Image.open(io.BytesIO(blob))
    side = 256 if getattr(im, "n_frames", 1) > 1 else 1024
    frames, ms = [], []
    for f in ImageSequence.Iterator(im):
        if len(frames) >= 300:
            break
        ms.append(f.info.get("duration", 0) or 100)
        rgba = f.convert("RGBA")
        rgba.thumbnail((side, side))
        flat = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
        flat.alpha_composite(rgba)
        frames.append(flat.convert("RGB" if color else "L"))
    w, h = frames[0].size
    return {"w": w, "h": h, "n": len(frames),
            "fps": min(MAX_FPS, max(1, round(1000 / (sum(ms) / len(ms)), 3))),
            "data": base64.b64encode(b"".join(f.tobytes() for f in frames)).decode()}


class Memory:
    """Remembers what was on, so the laptop looks the same after a reboot."""

    path = DATA / "last.json"

    @classmethod
    def save(cls):
        c = LID.clip
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = cls.path.with_suffix(".tmp")
        on = DECK.on
        tmp.write_text(json.dumps({
            "lid": c and {"name": c["name"], "fps": c["fps"], "data": base64.b64encode(c["data"]).decode()},
            "look": DECK.look, "on": on, "shared": on and DECK.shared and [DECK.shared[0].hex(), DECK.shared[1]],
            "layers": on and {k: {"n": n, "fps": f, "data": base64.b64encode(d).decode()}
                              for k, (n, f, d) in DECK.layers.items()}}))
        tmp.replace(cls.path)

    @classmethod
    def restore(cls):
        try:
            m = json.loads(cls.path.read_text())
            if m.get("look") and m.get("on") and m.get("layers"):
                sh = m.get("shared")
                DECK.set(m["look"], read_layers(m["layers"]), sh and (bytes.fromhex(sh[0]), sh[1]), read_react(m["look"]))
            if m.get("lid") and LID.supported:
                clip = m["lid"]["name"], m["lid"]["fps"], base64.b64decode(m["lid"]["data"])
                threading.Thread(target=cls.lid_back, args=clip, daemon=True).start()
        except (OSError, ValueError, KeyError, TypeError):
            pass

    @staticmethod
    def lid_back(name, fps, data, tries=60, wait=1.0):
        """Play the lid clip again. At boot its controller can show up after we do."""
        for _ in range(tries):
            with LID.lock:
                if LID.clip or other_writers():         # the page or the ripple got there first
                    return
                try:
                    return LID.play(name, fps, data)
                except OSError:                         # not there yet, or not ours yet
                    pass
            time.sleep(wait)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    hosts = {"localhost", "127.0.0.1"}

    def log_message(self, *_):
        pass

    def reply(self, code, body, kind="application/json"):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        """Only our own page, reached by a name we know, may drive the lights."""
        host = self.headers.get("Host", "")
        if host.rsplit(":", 1)[0].lower() not in self.hosts:
            return False
        origin = self.headers.get("Origin")
        return origin is None or urlparse(origin).netloc == host

    def state(self):
        return {"model": MODEL, "lid": LID.state(), "deck": DECK.state(),
                "on": bool(LID.clip or DECK.on), "page": page_version()}

    def do_GET(self):
        if not self.trusted():
            return self.reply(403, {"error": "unknown host"})
        path = urlparse(self.path).path
        if path == "/api/state":
            return self.reply(200, self.state())
        if path == "/api/look":
            return self.reply(200, {"rev": DECK.rev, "look": DECK.look})
        if path == "/api/playing":
            c = LID.clip
            if not c:
                return self.reply(404, {"error": "lid is off"})
            return self.reply(200, {**{k: c[k] for k in ("name", "fps", "n", "crc")},
                                    "data": base64.b64encode(c["data"]).decode()})
        if path == "/api/library":
            return self.reply(200, {kind: self.folder(f) for kind, f in FOLDERS.items()})
        file = WEB / ("index.html" if path == "/" else path.lstrip("/"))
        if file.resolve().parent == WEB and file.is_file():
            kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            return self.reply(200, file.read_bytes(), f"{kind}; charset=utf-8")
        self.reply(404, {"error": "not found"})

    @staticmethod
    def folder(f):
        out = []
        for p in sorted(f.glob("*.json")):
            try:
                out.append(json.loads(p.read_text()) | {"id": p.stem})
            except (OSError, ValueError):
                continue
        return out

    def do_POST(self):
        if not self.trusted():
            return self.reply(403, {"error": "unknown origin"})
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size < 0:
                raise ValueError
        except ValueError:
            self.close_connection = True
            return self.reply(400, {"error": "bad Content-Length"})
        if size > (24_000_000 if url.path == "/api/decode" else MAX_FRAMES * LEDS):
            self.close_connection = True
            return self.reply(413, {"error": "too large"})
        body = self.rfile.read(size)
        try:
            return self.route(url.path, q, body)
        except KeyError as e:
            return self.reply(400, {"error": f"missing {e}"})
        except (ValueError, TypeError, AttributeError) as e:
            return self.reply(400, {"error": f"bad request: {e}"})
        except OSError as e:
            return self.reply(503, {"error": str(e)})

    @staticmethod
    def clip_args(q, body):
        if not body or len(body) % LEDS:
            raise ValueError(f"a clip is a multiple of {LEDS} bytes")
        return q.get("name", "Untitled")[:60], min(MAX_FPS, max(0.2, float(q.get("fps", 15)))), body

    def route(self, path, q, body):
        if path == "/api/play":
            args = self.clip_args(q, body)
            if other_writers():
                return self.reply(409, {"error": RIPPLE})
            LID.play(*args)
            Memory.save()
            return self.reply(200, self.state())
        if path == "/api/lid-off":
            LID.stop()
            Memory.save()
            return self.reply(200, self.state())
        if path == "/api/look":
            j = json.loads(body)
            shared = j.get("shared") or shared_from(j["look"])
            rgb, effect = bytes.fromhex(shared["color"]), int(shared["effect"])
            if len(rgb) != 3 or effect not in (0, 1, 2):
                raise ValueError("bad shared color")
            DECK.set(j["look"], read_layers(j["layers"]), (rgb, effect), read_react(j["look"]))
            Memory.save()
            return self.reply(200, self.state())
        if path == "/api/stop":
            LID.stop()
            DECK.release()
            Memory.save()
            return self.reply(200, self.state())
        if path == "/api/verify":
            r = LID.verify()
            return self.reply(200, r) if r else self.reply(409, {"error": "lid is off"})
        if path in ("/api/save", "/api/save-scene"):
            if path == "/api/save":
                name, fps, data = self.clip_args(q, body)
                item = {"name": name, "note": q.get("note", "")[:120], "fps": fps,
                        "n": len(data) // LEDS, "data": base64.b64encode(data).decode()}
            else:
                item = json.loads(body)
                name = str(item["name"])[:60]
            folder = FOLDERS["designs" if path == "/api/save" else "scenes"]
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{slug(name)}.json").write_text(json.dumps(item))
            return self.reply(200, {"id": slug(name)})
        if path == "/api/delete":
            folder = {"design": "designs", "scene": "scenes"}[q["kind"]]
            (FOLDERS[folder] / f"{slug(q['id'])}.json").unlink(missing_ok=True)
            return self.reply(200, {})
        if path == "/api/decode":
            try:
                return self.reply(200, decode_image(body, q.get("color") == "1"))
            except ImportError:
                return self.reply(501, {"error": "GIF import needs Pillow: sudo apt install python3-pil"})
            except Exception as e:
                raise ValueError(f"can not read that image ({type(e).__name__})")
        self.reply(404, {"error": "not found"})


def tailnet():
    """(ip, names) of this machine on its tailnet, or (None, [])."""
    try:
        me = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True,
                                       timeout=5, check=True).stdout)["Self"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return None, []
    ip = next((a for a in me.get("TailscaleIPs") or [] if "." in a), None)
    dns = me.get("DNSName", "").rstrip(".").lower()
    return ip, [n for n in (ip, dns, dns.split(".")[0]) if n]


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):      # a closed tab is not an error
            super().handle_error(request, client_address)


def listen(addr, port):
    server = Server((addr, port), Handler)
    Handler.hosts |= {addr}
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"beastctl on http://{addr}:{port}", flush=True)


def join_tailnet(port, wait=5):
    """Also listen on the Tailscale address. At boot Tailscale can be late, or
    absent without a network, so the lights and the local page never wait for it."""
    me = socket.gethostname().lower()
    try:
        if socket.gethostbyname(me) == "127.0.1.1":     # Debian and Ubuntu do this
            listen("127.0.1.1", port)
            Handler.hosts |= {me}
    except OSError:
        pass
    while True:
        ip, names = tailnet()
        if ip:
            try:
                listen(ip, port)
                Handler.hosts |= set(names)
                return
            except OSError:                             # the address is not up yet
                pass
        time.sleep(wait)


def main():
    global MODEL, LID, DECK
    ap = argparse.ArgumentParser(description="beastctl control room")
    ap.add_argument("--port", type=int, default=7107)
    ap.add_argument("--tailnet", action="store_true",
                    help="also listen on this machine's Tailscale address. There is no login: "
                         "every device on the tailnet can then drive the lights")
    ap.add_argument("--keyboard", choices=("auto", "live", "shared", "off"), default="auto",
                    help="keys, eye and base. live: every light on its own, animated (auto picks this "
                         "on the SCAR 18). shared: one color for all three")
    ap.add_argument("--react", action="store_true",
                    help="let key presses light the keys. This reads the keyboard: a press becomes light "
                         "and is never stored or sent")
    ap.add_argument("--force-lid", action="store_true",
                    help="drive the lid on a board that is not in the supported list")
    a = ap.parse_args()

    MODEL = model(a.force_lid)
    LID = Lid(MODEL["lid"])
    DECK = Deck(("live" if MODEL["board"].startswith("G835") else "off") if a.keyboard == "auto" else a.keyboard, a.react)
    listen("127.0.0.1", a.port)
    Memory.restore()
    if a.tailnet:
        threading.Thread(target=join_tailnet, args=(a.port,), daemon=True).start()
    threading.Event().wait()


if __name__ == "__main__":
    main()
