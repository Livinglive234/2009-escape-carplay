import asyncio
import json
import os
import tempfile
import unittest

from glue.desktop import Passcode, valid_code, MAX_TRIES
from glue.state import (
    Brain, PiReady, ShellButton, CarSpeed, CarReverse, AudioEvent, DesktopUnlocked, DesktopEnded,
    StartDesktop, StopDesktop, Tick, Focus, ShowPage, PI, HOME, CARPLAY, DESKTOP, DESKTOP_LOCK, WIFI,
)
from glue.wifi import FakeNm, Wifi, in_range, parse_saved, parse_scan, split_terse


def on_home() -> Brain:
    b = Brain()
    b.handle(PiReady())
    b.handle(CarSpeed(0))                      # a fresh reading: parked
    b.handle(ShellButton("home"))
    assert (b.display, b.page) == (PI, HOME)
    return b


def unlocked() -> tuple:
    b = on_home()
    b.handle(ShellButton("desktop"))
    out = b.handle(DesktopUnlocked())
    return b, out


class DesktopRules(unittest.TestCase):
    def test_no_speed_reading_means_no_desktop(self):
        b = Brain()
        b.handle(PiReady())
        b.handle(ShellButton("home"))
        b.handle(ShellButton("desktop"))
        self.assertEqual(b.page, HOME)

    def test_stale_speed_logs_out(self):
        b, _ = unlocked()
        self.assertTrue(b.desktop)
        b.handle(Tick(now=3.0))
        self.assertTrue(b.desktop)                 # 3 s old: still fresh
        out = b.handle(Tick(now=6.0))
        self.assertFalse(b.desktop)                # no reading for 6 s: treated as moving
        self.assertIn(StopDesktop(), out)
        self.assertEqual(b.page, HOME)

    def test_fresh_readings_keep_it_open(self):
        b, _ = unlocked()
        for t in range(1, 30):
            b.handle(Tick(now=float(t)))
            b.handle(CarSpeed(0))
        self.assertTrue(b.desktop)

    def test_opens_passcode_page_when_parked(self):
        b = on_home()
        b.handle(ShellButton("desktop"))
        self.assertEqual(b.page, DESKTOP_LOCK)

    def test_opens_from_the_factory_state_too(self):
        b = Brain()
        b.handle(PiReady())
        b.handle(CarSpeed(0))
        self.assertNotEqual(b.display, PI)
        b.handle(ShellButton("desktop"))
        self.assertEqual((b.display, b.page), (PI, DESKTOP_LOCK))

    def test_not_while_moving(self):
        b = on_home()
        b.handle(CarSpeed(3))
        b.handle(ShellButton("desktop"))
        self.assertEqual(b.page, HOME)

    def test_unlock_starts_it_and_gives_it_the_screen(self):
        b, out = unlocked()
        self.assertTrue(b.desktop)
        self.assertEqual(b.page, DESKTOP)
        self.assertIn(StartDesktop(), out)
        self.assertIn(Focus("desktop"), out)

    def test_log_out_returns_to_the_shell(self):
        b, _ = unlocked()
        out = b.handle(DesktopEnded())
        self.assertFalse(b.desktop)
        self.assertEqual(b.page, HOME)
        self.assertIn(Focus("shell"), out)

    def test_moving_off_logs_out_and_snaps_back(self):
        b, _ = unlocked()
        out = b.handle(CarSpeed(1.5))
        self.assertIn(StopDesktop(), out)
        self.assertEqual(b.page, HOME)
        self.assertIn(Focus("shell"), out)
        self.assertFalse(b.desktop)
        out = b.handle(DesktopEnded())               # the session ending afterwards changes nothing
        self.assertEqual(b.page, HOME)

    def test_reverse_logs_out(self):
        b, _ = unlocked()
        out = b.handle(CarReverse(True))
        self.assertIn(StopDesktop(), out)
        self.assertNotEqual(b.page, DESKTOP)

    def test_moving_closes_the_passcode_page(self):
        b = on_home()
        b.handle(ShellButton("desktop"))
        b.handle(CarSpeed(4))
        self.assertEqual(b.page, HOME)
        b.handle(DesktopUnlocked())                   # a late unlock doesn't open it
        self.assertFalse(b.desktop)

    def test_call_does_not_take_the_screen_from_the_desktop(self):
        b, _ = unlocked()
        b.phone = True
        b.handle(AudioEvent("call", True))
        self.assertEqual(b.page, DESKTOP)

    def test_back_from_passcode_page(self):
        b = on_home()
        b.handle(ShellButton("desktop"))
        b.handle(ShellButton("leave-desktop-lock"))
        self.assertEqual(b.page, HOME)

    def test_wifi_page(self):
        b = on_home()
        out = b.handle(ShellButton("wifi"))
        self.assertEqual(b.page, WIFI)
        self.assertIn(ShowPage(WIFI), out)


class PasscodeStore(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "desktop.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_valid_codes(self):
        self.assertTrue(valid_code("1234"))
        self.assertTrue(valid_code("12345678"))
        for bad in ("123", "123456789", "12a4", "", None, 1234):
            self.assertFalse(valid_code(bad))

    def test_set_check_and_no_plain_code_on_disk(self):
        p = Passcode(self.path)
        self.assertFalse(p.is_set)
        p.set("4321")
        self.assertTrue(Passcode(self.path).check("4321", 0))
        self.assertFalse(Passcode(self.path).check("4322", 0))
        # compare whole stored values: the random hex salt/hash can contain "4321" by chance
        # (about 1 run in 700), so a substring search over the file flakes
        with open(self.path) as f:
            stored = json.load(f)
        self.assertNotIn("4321", [str(v) for v in stored.values()])

    def test_lockout_after_wrong_tries(self):
        p = Passcode(self.path)
        p.set("4321")
        for _ in range(MAX_TRIES):
            self.assertFalse(p.check("0000", 100))
        self.assertGreater(p.locked_for(100), 0)
        self.assertFalse(p.check("4321", 101))       # even the right code, while locked
        self.assertTrue(p.check("4321", 100 + p.locked_for(100) + 1))


class WifiParsing(unittest.TestCase):
    def test_split_terse_escapes(self):
        self.assertEqual(split_terse(r"My\:Net:abc:802-11-wireless:no:yes"),
                         ["My:Net", "abc", "802-11-wireless", "no", "yes"])

    def test_saved_and_scan(self):
        saved = parse_saved("Home:u1:802-11-wireless:yes:no\nWired:u2:802-3-ethernet:yes:yes\n"
                            "Phone:u3:802-11-wireless:no:yes\n")
        self.assertEqual([c["uuid"] for c in saved], ["u1", "u3"])
        scan = parse_scan("Home:40:WPA2\nHome:70:WPA2\nCafe:90:--\n:30:WPA2\n")
        self.assertEqual(scan["Home"]["signal"], 70)
        self.assertFalse(scan["Cafe"]["secure"])
        rows = in_range(saved, {"u1": "Home", "u3": "Phone"}, scan)
        self.assertEqual([r["uuid"] for r in rows], ["u3", "u1"])   # connected first


class WifiAutoconnect(unittest.TestCase):
    def test_saved_networks_are_kept_off_autoconnect(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "wifi.json")
            with open(path, "w") as f:
                json.dump({"saved": [{"name": "Home", "ssid": "Home", "uuid": "u1", "autoconnect": True},
                                     {"name": "Far", "ssid": "Far", "uuid": "u2", "autoconnect": True}],
                           "range": {"Home": 60}, "active": None}, f)
            sent = []
            w = Wifi(FakeNm(path), lambda **f: sent.append(f))
            radio = lambda: json.load(open(path)).get("radio", False)

            async def go():
                await w.action({"action": "list"})        # page opened: no scan, radio stays off
                self.assertFalse(radio())
                self.assertEqual(sent[-1]["networks"], [])
                with open(path) as f:
                    self.assertFalse(any(c["autoconnect"] for c in json.load(f)["saved"]))
                await w.action({"action": "scan"})        # Scan: radio on, then the list
                self.assertTrue(radio())
                self.assertEqual([n["ssid"] for n in sent[-1]["networks"]], ["Home"])   # in range only
                await w.action({"action": "connect", "uuid": "u1"})
                self.assertTrue(sent[-1]["networks"][0]["active"])
                await w.action({"action": "connect", "uuid": "u2"})
                self.assertTrue(sent[-1]["error"])                                   # not in range
                await w.action({"action": "disconnect", "uuid": "u1"})
                self.assertFalse(radio())                 # left the network: quiet again
                self.assertEqual([n["ssid"] for n in sent[-1]["networks"]], ["Home"])  # last scan kept

            asyncio.run(go())

    def test_radio_goes_off_after_a_scan_nobody_uses(self):
        import glue.wifi as wifi
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "wifi.json")
            with open(path, "w") as f:
                json.dump({"saved": [], "range": {"Home": 60}, "active": None}, f)
            w = Wifi(FakeNm(path), lambda **f: None)

            async def go():
                old, wifi.RADIO_HOLD = wifi.RADIO_HOLD, 0.0
                try:
                    await w.action({"action": "scan"})
                    self.assertTrue(json.load(open(path))["radio"])
                    await w._maybe_off()
                    self.assertFalse(json.load(open(path))["radio"])
                finally:
                    wifi.RADIO_HOLD = old

            asyncio.run(go())


if __name__ == "__main__":
    unittest.main()


class Sweep(unittest.TestCase):
    def test_marked_pids_matches_only_the_token(self):
        from glue.desktop import marked_pids
        with tempfile.TemporaryDirectory() as d:
            for pid, env in (("123", b"A=1\0ESCAPI_DESKTOP=abc\0"), ("124", b"ESCAPI_DESKTOP=abcd\0"),
                             ("self", b"ESCAPI_DESKTOP=abc\0")):
                os.makedirs(os.path.join(d, pid))
                with open(os.path.join(d, pid, "environ"), "wb") as f:
                    f.write(env)
            self.assertEqual(marked_pids("ESCAPI_DESKTOP", "abc", d), [123])
            self.assertEqual(marked_pids("ESCAPI_DESKTOP", "", d), [])
