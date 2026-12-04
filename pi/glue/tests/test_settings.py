import json
import os
import tempfile
import unittest

from glue import state
from glue.main import Glue, sim_config


class SettingsPage(unittest.IsolatedAsyncioTestCase):
    async def test_set_saves_and_reloads(self):
        with tempfile.TemporaryDirectory() as d:
            g = Glue(sim_config(d))
            sent = []
            g.shell.send = lambda t, **f: sent.append((t, f))
            g._setting({"t": "setting", "name": "call_screen", "value": False})
            g._setting({"t": "setting", "name": "call_screen", "value": "no"})      # ignored
            g._setting({"t": "setting", "name": "early_switch_timeout", "value": True})  # not a user setting
            self.assertFalse(g.brain.settings.call_screen)
            with open(os.path.join(d, "settings.json")) as f:
                self.assertFalse(json.load(f)["call_screen"])
            self.assertEqual(len(sent), 1)
            self.assertEqual(sent[0][0], "settings")
            self.assertFalse(sent[0][1]["values"]["call_screen"])
            self.assertFalse(Glue(sim_config(d)).brain.settings.call_screen)     # reloaded


class AutoshowOff(unittest.TestCase):
    def test_no_autoshow_when_off(self):
        b = state.Brain()
        b.settings.startup_autoshow = False
        b.handle(state.PiReady())
        b.handle(state.PhoneConnected(name="iPhone"))
        b.handle(state.FordBootDone(now=0))
        self.assertEqual(b.display, state.FACTORY)


if __name__ == "__main__":
    unittest.main()
