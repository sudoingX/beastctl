"""Server tests. No hardware is touched: python3 -m unittest discover tests"""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server  # noqa: E402

import beastctl_lights as lights  # noqa: E402

RED, BLUE = b"\xff\0\0", b"\0\0\xff"


def layers(keys=RED, eye=BLUE, base=b"\0\0\0"):
    return {"keys": (1, 1.0, keys * 104), "eye": (1, 1.0, eye), "base": (1, 1.0, base * 12)}


class Reports(unittest.TestCase):
    """The wire format that was proven on a G835LX."""

    def test_layout(self):
        frame = bytearray(351)
        frame[42 * 3:42 * 3 + 3] = RED                  # W
        frame[lights.EYE * 3:lights.EYE * 3 + 3] = BLUE
        frame[111 * 3:111 * 3 + 3] = b"\1\2\3"          # right side, front: first zone on the wire
        r = lights.reports(bytes(frame))
        self.assertEqual(len(r), 13)
        self.assertTrue(all(len(x) == 64 for x in r))
        self.assertEqual([x[6] for x in r[:11]], list(range(0, 167, 16)))
        self.assertEqual([x[7] for x in r[:11]], [16] * 10 + [7])
        self.assertEqual(r[4][:9], bytes([0x5D, 0xBC, 0, 1, 1, 1, 64, 16, 0]))
        self.assertEqual(r[4][9 + 3:9 + 6], RED)        # slot 65 is W
        self.assertEqual(sum(map(bool, b"".join(x[9:] for x in r[:11]))), 1)
        self.assertEqual(r[11][:12], b"\x5d\xbc\2\1\0\0\0\0\0\1\2\3")
        self.assertEqual(r[12][:12], b"\x5d\xbc\0\1\4\0\0\0\0" + BLUE)

    def test_every_lamp_has_its_own_slots(self):
        used = [s for ss in lights.KEY_SLOTS.values() for s in ss]
        self.assertEqual(sorted(lights.KEY_SLOTS), list(range(104)))
        self.assertEqual(len(used), len(set(used)))
        self.assertLess(max(used), lights.SLOTS)
        self.assertEqual(sorted(lights.BASE_ORDER), list(range(105, 117)))

    def test_key_slots_agree_with_the_older_key_map(self):
        import beastctl_kbd_v6 as v6
        old = {k: r * 16 + (c - 9) // 3 for k, (r, c) in v6.KEY_MAP.items() if r < 11}
        for name, lamp in {"esc": 5, "f1": 6, "f12": 17, "tilde": 22, "q": 41, "w": 42, "a": 59, "s": 60, "d": 61,
                           "l": 67, "z": 75, "lshift": 74, "lctrl": 91, "vol_down": 0}.items():
            self.assertIn(old[name], lights.KEY_SLOTS[lamp], name)

    def test_the_published_light_map_is_true(self):
        import re
        text = (Path(__file__).resolve().parents[1] / "docs" / "light-map.md").read_text()
        rows = re.findall(r"^\| `key-(\d+)` \|.*\| ([\d, ]+) \|$", text, re.M)
        self.assertEqual({int(k): tuple(map(int, s.split(", "))) for k, s in rows}, lights.KEY_SLOTS)
        base = re.findall(r"^\| `base-(\d+)` \|.*\| (\d+) \|$", text, re.M)
        self.assertEqual([104 + int(b) for b, _ in sorted(base, key=lambda x: int(x[1]))], list(lights.BASE_ORDER))

    def test_only_changes_are_sent(self):
        dev, sent = lights.Lights(), []
        dev._send = sent.append
        dev.show(bytes(351))
        self.assertEqual(len(sent), 13)
        dev.show(bytes(351))
        self.assertEqual(len(sent), 13)
        f = bytearray(351)
        f[lights.EYE * 3] = 9
        dev.show(bytes(f))
        self.assertEqual(len(sent), 14)
        dev.show(bytes(f), full=True)
        self.assertEqual(len(sent), 27)


class KeyPresses(unittest.TestCase):
    def report(self, *codes, mods=0, bitmap=()):
        r = bytearray(61)
        r[0], r[1] = 1, mods
        r[3:3 + len(codes)] = bytes(codes)
        for c in bitmap:
            r[33 + c // 8] |= 1 << c % 8
        return bytes(r)

    def test_reports_become_lamps(self):
        import beastctl_keys as keys
        self.assertEqual(keys.down(self.report(0x1A)), {0x1A})
        self.assertEqual(keys.down(self.report(0x1A, mods=2, bitmap=(0x04,))), {0x1A, 0xE1, 0x04})
        self.assertEqual(keys.down(self.report()), set())
        self.assertIsNone(keys.down(bytes([0x5A]) + bytes(20)))
        self.assertEqual([keys.LAMP_OF[c] for c in (0x1A, 0x04, 0x2C, 0x58, 0x52)], [42, 59, 95, 90, 86])

    def test_the_math_is_the_same_in_the_page(self):
        import json
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("needs node")
        cases = [(fx, d, a) for fx in server.REACT for d in (0, 0.5, 14, 60, 190) for a in (0, 0.05, 0.31, 0.7, 1.05, 2)]
        web = Path(server.WEB)
        js = f"""const fs=require('fs'),vm=require('vm'),c=vm.createContext({{Math}});for(const f of ['geometry.js','lights.js'])vm.runInContext(fs.readFileSync('{web}/'+f,'utf8'),c);
        vm.runInContext('globalThis.go=x=>x.map(q=>reactAt(...q))',c);console.log(JSON.stringify(c.go({json.dumps(cases)})))"""
        page = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
        for case, theirs in zip(cases, page):
            self.assertAlmostEqual(server.react(*case), theirs, places=9, msg=case)

    def test_a_press_lights_the_key_and_leaves_no_trace(self):
        d = server.Deck("off")
        d.set({}, layers(keys=b"\0\0\0"), react=("fade", BLUE))
        d.press(42)
        now = d.hits[0][1]
        f = d.pressed(bytes(351), now)
        self.assertEqual((f[42 * 3:42 * 3 + 3], sum(f)), (BLUE, 255))
        self.assertEqual(d.pressed(bytes(351), now + 1), bytes(351))
        self.assertEqual(len(d.hits), 0)
        self.assertNotIn("42", str({k: v for k, v in d.state().items() if k != "elapsed"}))
        d.release()
        d.press(42)
        self.assertEqual(len(d.hits), 0)                # off means off


class Playing(unittest.TestCase):
    def deck(self, mode="live", **patches):
        for target, name, value in ((lights, "find_device", lambda: os.devnull), (server.Deck, "PAUSE", 0.0),
                                    (server.Deck, "SETTLE", 0.02), (server.Deck, "GAP", 0.0)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: (server.DATA / "keyboard-tripped").unlink(missing_ok=True))
        return server.Deck(mode)

    def test_loops_play_at_their_own_pace(self):
        d = server.Deck("off")
        d.set({}, {"keys": (2, 10.0, b"\1" * 312 + b"\2" * 312), "eye": (3, 5.0, b"\1\1\1\2\2\2\3\3\3"),
                   "base": (1, 1.0, b"\7" * 36)})
        got = [(d.frame(t)[0], d.frame(t)[312], d.frame(t)[-1]) for t in (0, .1, .2, .4, .6)]
        self.assertEqual(got, [(1, 1, 7), (2, 1, 7), (1, 2, 7), (1, 3, 7), (1, 1, 7)])
        self.assertEqual(len(d.frame(0)), 351)

    def test_off_never_writes(self):
        with mock.patch.object(lights.Lights, "_send") as send:
            self.deck("off").set({}, layers())
            time.sleep(0.1)
            send.assert_not_called()

    def test_a_still_look_is_sent_once(self):
        with mock.patch.object(lights.Lights, "_send") as send:
            self.deck().set({}, layers())
            time.sleep(0.3)
            self.assertEqual(send.call_count, 14)       # start, then 13 reports

    def test_three_errors_stop_everything_until_reboot(self):
        with mock.patch.object(lights.Lights, "_send", side_effect=OSError(71, "Protocol error")) as send:
            d = self.deck()
            d.set({}, layers())
            time.sleep(0.2)
            self.assertEqual(send.call_count, 3)
            self.assertEqual(d.state()["mode"], "off")
            again = server.Deck("live")                 # a restarted server, same boot
            again.set({}, layers())
            time.sleep(0.1)
            self.assertEqual(send.call_count, 3)

    def test_a_late_keyboard_is_waited_for_not_counted_as_failing(self):
        with mock.patch.object(lights.Lights, "_send") as send:
            d = self.deck()
            here = []
            with mock.patch.object(lights, "find_device", lambda: here and here[0] or None):
                d.set({}, layers())
                for _ in range(6):                      # six looks, each would have been a strike
                    d.wake.set()
                    time.sleep(0.02)
                self.assertEqual((d.errors, d.error, send.call_count), ([], None, 0))
                here.append(os.devnull)
                d.wake.set()
                time.sleep(0.3)
                self.assertEqual(send.call_count, 14)

    def test_a_late_lid_gets_its_clip_back(self):
        lid = mock.MagicMock(clip=None)
        lid.play.side_effect = [OSError("not there"), PermissionError("not ours yet"), None]
        with mock.patch.object(server, "LID", lid, create=True), mock.patch.object(server, "other_writers", lambda: []):
            server.Memory.lid_back("x", 1.0, bytes(810), wait=0)
        self.assertEqual(lid.play.call_count, 3)
        lid = mock.MagicMock(clip={"name": "picked meanwhile"})
        with mock.patch.object(server, "LID", lid, create=True), mock.patch.object(server, "other_writers", lambda: []):
            server.Memory.lid_back("x", 1.0, bytes(810), wait=0)
        lid.play.assert_not_called()

    def test_shared_sends_the_proven_bytes_once(self):
        """Same reports, in the same order, as beastctl_kbd_v6.py --color FF0000."""
        import beastctl_kbd_v6 as v6
        old = []
        kbd = v6.Keyboard()
        with mock.patch.object(kbd, "set_feature", lambda d: old.append(("feature", bytes(d)))), \
                mock.patch.object(kbd, "write_output", lambda d: old.append(("output", bytes(d)))), \
                mock.patch("builtins.print"):
            kbd.init_handshake()
            kbd.set_zone_color(255, 0, 0)
            kbd.apply()
        self.assertEqual(server.Deck.shared_reports(RED, 0), old)
        sent = []
        with mock.patch.object(server.anime, "send_feature_report", lambda fd, r: sent.append(("feature", bytes(r)))), \
                mock.patch.object(server.os, "write", lambda fd, r: sent.append(("output", bytes(r)))):
            d = self.deck("shared")
            for shade in range(40):                     # dragging a color picker
                d.set({}, layers(), (bytes([shade, 0, 0]), 0))
                time.sleep(0.002)
            d.set({}, layers(), (RED, 0))
            time.sleep(0.25)
        self.assertEqual(sent, old)

    def test_bad_layers_are_refused(self):
        import base64
        good = {"n": 1, "fps": 1, "data": base64.b64encode(bytes(312)).decode()}
        with self.assertRaises(ValueError):
            server.read_layers({"keys": {**good, "n": 2}})
        with self.assertRaises(ValueError):
            server.read_layers({"keys": {**good, "n": 99999}})


class SharedColor(unittest.TestCase):
    def look(self, **on):
        base = {"fx": "still", "a": "#102030", "b": "#000000", "level": 50, "on": False}
        return {"layers": {k: {**base, **on.get(k, {})} for k in ("keys", "eye", "base")}}

    def test_a_tab_without_shared_support_still_gets_its_color(self):
        self.assertEqual(server.shared_from(self.look(keys={"on": True, "a": "#ff8000", "fx": "wave"})),
                         {"color": "804000", "effect": 0})
        self.assertEqual(server.shared_from(self.look(base={"on": True, "fx": "breathe"})), {"color": "081018", "effect": 1})
        self.assertEqual(server.shared_from(self.look()), {"color": "000000", "effect": 0})


class Web(unittest.TestCase):
    def handler(self, host, origin=None):
        h = server.Handler.__new__(server.Handler)
        h.headers = {"Host": host, **({"Origin": origin} if origin else {})}
        return h

    def test_only_known_hosts_and_our_own_origin(self):
        self.assertTrue(self.handler("localhost:7107").trusted())
        self.assertTrue(self.handler("localhost:7107", "http://localhost:7107").trusted())
        self.assertFalse(self.handler("evil.example:7107").trusted())
        self.assertFalse(self.handler("localhost:7107", "http://evil.example").trusted())

    def test_broken_requests_get_an_answer(self):
        import http.client
        import json
        server.MODEL, server.LID, server.DECK = {"board": ""}, mock.Mock(clip=None), server.Deck("off")
        srv = server.Server(("127.0.0.1", 0), server.Handler)
        import threading
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        for path in ("/api/look", "/api/save-scene", "/api/play", "/api/delete"):
            for body in (b"[]", b"null", b"5", b"", b"\xff", b'{"look":{"layers":"x"}}', b'{"look":null,"layers":null}'):
                c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
                c.request("POST", path, body)
                r = c.getresponse()
                self.assertEqual(r.status, 400, (path, body))
                self.assertIn("error", json.loads(r.read()))
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
        c.putrequest("POST", "/api/look")
        c.putheader("Content-Length", "-5")
        c.endheaders()
        self.assertEqual(c.getresponse().status, 400)

    def test_saved_names_can_not_leave_the_folder(self):
        for bad in ("../../etc/passwd", "/abs", "..", "a/b"):
            self.assertRegex(server.slug(bad), r"^[a-z0-9-]+$")

    def test_a_missing_tailnet_does_not_hold_anything_up(self):
        answers = [(None, []), (None, []), ("100.64.0.1", ["100.64.0.1", "box"])]
        got = []
        with mock.patch.object(server, "tailnet", lambda: answers.pop(0)), \
                mock.patch.object(server, "listen", lambda a, p: got.append(a)), \
                mock.patch.object(server.socket, "gethostbyname", lambda n: "192.168.1.5"):
            server.join_tailnet(7107, wait=0)
        self.assertEqual(got, ["100.64.0.1"])

    def test_boards(self):
        with mock.patch.object(server, "dmi", lambda n: {"board_name": "GA402RJ"}.get(n, "")):
            self.assertFalse(server.model()["lid"])
            self.assertTrue(server.model(force=True)["lid"])
        with mock.patch.object(server, "dmi", lambda n: {"board_name": "G835LW"}.get(n, "")):
            m = server.model()
            self.assertTrue(m["lid"])
            self.assertFalse(m["tested"])


if __name__ == "__main__":
    unittest.main()
