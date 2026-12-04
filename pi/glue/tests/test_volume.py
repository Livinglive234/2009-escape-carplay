import unittest

from glue.volume import MAX_MISSES, PRESS_TIMEOUT, Volume


def presses(out):
    return [c[1] for c in out if c[0] == "press"]


class Readings(unittest.TestCase):
    def test_driver_change_opens_popup_and_sets_music_level(self):
        v = Volume()
        out = v.on_level(12, 0)
        self.assertEqual(out[-1][0], "popup")
        self.assertEqual(v.music_level, 12)
        self.assertEqual(v.on_level(12, 1), [])        # same level: nothing

    def test_popup_slider_steps_the_radio(self):
        v = Volume()
        v.on_level(10, 0)
        self.assertEqual(presses(v.set_main(12, 1)), ["vol-up"])
        self.assertEqual(presses(v.on_level(11, 1.1)), ["vol-up"])
        out = v.on_level(12, 1.2)
        self.assertEqual(presses(out), [])
        self.assertEqual(out[-1][1]["level"], 12)        # the open popup follows the radio
        self.assertFalse(out[-1][1]["show"])            # but our own steps don't open it
        self.assertIsNone(v.target)

    def test_press_retries_then_gives_up(self):
        v = Volume()
        v.on_level(10, 0)
        v.set_main(5, 1)
        t = 1
        for _ in range(MAX_MISSES - 1):
            t += PRESS_TIMEOUT + 0.01
            self.assertEqual(presses(v.tick(t)), ["vol-down"])
        t += PRESS_TIMEOUT + 0.01
        self.assertEqual(v.tick(t), [])
        self.assertIsNone(v.target)


class Calls(unittest.TestCase):
    def test_call_level_remembered_and_music_restored(self):
        v = Volume()
        v.on_level(10, 0)
        self.assertEqual(v.call(True, 1), [])           # no call level yet: stay
        out = v.on_level(18, 2)                         # driver turns it up during the call
        self.assertIn(("save",), out)
        self.assertEqual(v.call_level, 18)
        self.assertEqual(presses(v.call(False, 3)), ["vol-down"])   # back toward 10
        for lvl in range(17, 9, -1):
            v.on_level(lvl, 3.1)
        self.assertIsNone(v.target)
        self.assertEqual(v.level, 10)
        # next call starts at 18
        self.assertEqual(presses(v.call(True, 10)), ["vol-up"])
        self.assertEqual(v.target, 18)

    def test_saved_round_trip(self):
        v = Volume(call_level=15, nav=0.5)
        w = Volume()
        w.load(v.saved())
        self.assertEqual((w.call_level, w.nav, w.siri), (15, 0.5, 1.0))
        w.load({"nav": 7})
        self.assertEqual(w.nav, 1.0)                    # clamped


class Relative(unittest.TestCase):
    def test_nav_and_siri_gains(self):
        v = Volume()
        self.assertIn(("gain", "aux", 0.4), v.set_relative("nav", 0.4))
        out = v.set_relative("siri", 0.6)
        self.assertFalse(any(c[0] == "gain" for c in out))   # Siri not active: no change yet
        self.assertEqual(v.siri_on(True), [("gain", "main", 0.6)])
        self.assertEqual(v.siri_on(False), [("gain", "main", 1.0)])
        self.assertEqual(v.set_relative("bass", 1), [])


if __name__ == "__main__":
    unittest.main()
