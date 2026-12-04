import asyncio
import unittest

from glue import state
from glue.links.fastcarplay import PhoneTracker
from glue.links.ionode import node_events
from glue.links.shell import shell_events
from glue.sources import SourceSelector


class FastCarPlayEvents(unittest.TestCase):
    def test_status_twice_connects_once(self):
        t = PhoneTracker()
        ev = t.events({"event": "status", "dongle": True, "phone": True, "name": "iPhone",
                       "method": "CarPlay", "wifi": 1})
        self.assertEqual(ev, [state.PhoneConnected(name="iPhone", kind="carplay", wired=False)])
        self.assertEqual(t.events({"event": "status", "dongle": True, "phone": True}), [])

    def test_android_and_wired(self):
        t = PhoneTracker()
        ev = t.events({"event": "status", "phone": True, "method": "AndroidAuto", "wifi": 0})
        self.assertEqual(ev[0].kind, "android-auto")
        self.assertTrue(ev[0].wired)

    def test_disconnects(self):
        for msg in ({"event": "phone", "connected": False},
                    {"event": "dongle", "online": False},
                    {"event": "status", "phone": False}):
            t = PhoneTracker()
            t.events({"event": "status", "phone": True})
            self.assertEqual(t.events(msg), [state.PhoneDisconnected()])
            self.assertEqual(t.events(msg), [])

    def test_fastcarplay_gone_drops_phone(self):
        t = PhoneTracker()
        t.events({"event": "status", "phone": True})
        self.assertEqual(t.reset(), [state.PhoneDisconnected()])

    def test_audio_events(self):
        t = PhoneTracker()
        self.assertEqual(t.events({"event": "audio", "kind": "call", "start": True, "code": 4}),
                         [state.AudioEvent("call", True)])
        self.assertEqual(t.events({"event": "audio", "kind": "media", "start": True}), [])


class IoNodeEvents(unittest.TestCase):
    def test_messages(self):
        self.assertEqual(node_events({"t": "ign", "on": False}, 0), [state.Ignition(False)])
        self.assertEqual(node_events({"t": "wheel", "button": "x", "ev": "combo"}, 0),
                         [state.WheelCombo()])
        self.assertEqual(node_events({"t": "wheel", "button": "voice", "ev": "hold"}, 0),
                         [state.VoiceHold()])
        self.assertEqual(node_events({"t": "wheel", "button": "voice", "ev": "down"}, 5),
                         [state.SyncLead(now=5, reason="wheel-voice")])
        self.assertEqual(node_events({"t": "wheel", "button": "seek-", "ev": "down"}, 0), [])
        self.assertEqual(node_events({"t": "usb-detect", "vid": 0x05AC}, 1),
                         [state.UsbDetect("phone", 1)])
        self.assertEqual(node_events({"t": "usb-detect", "vid": 1, "class": "storage"}, 1),
                         [state.UsbDetect("storage", 1)])
        self.assertEqual(node_events({"t": "shutdown"}, 0), [state.KeyOffWaitOver()])


class ShellEvents(unittest.TestCase):
    def test_messages(self):
        self.assertEqual(shell_events({"t": "button", "name": "factory"}, 0),
                         [state.ShellButton("factory")])
        self.assertEqual(shell_events({"t": "ford-boot-done"}, 7), [state.FordBootDone(now=7)])
        self.assertEqual(shell_events({"t": "sync-screen", "on": True}, 0),
                         [state.SyncScreen(True)])
        self.assertEqual(shell_events({"t": "sync-button"}, 0), [state.SyncButtonTap()])
        self.assertEqual(shell_events({"t": "phone", "action": "pair"}, 0), [])


class FakeRadio:
    """Steps through sources on each Media press, reporting after a delay."""
    ORDER = ["fm", "am", "cd", "siriusxm", "sync-usb"]

    def __init__(self, selector_ref, delay=0.01):
        self.source, self.presses, self.delay = "fm", 0, delay
        self.selector_ref = selector_ref

    def press(self):
        self.presses += 1
        self.source = self.ORDER[(self.ORDER.index(self.source) + 1) % len(self.ORDER)]
        src = self.source
        asyncio.get_running_loop().call_later(
            self.delay, lambda: self.selector_ref[0].source_changed(src))


class Selector(unittest.IsolatedAsyncioTestCase):
    async def _setup(self, direct=False):
        ref = []
        radio = FakeRadio(ref)
        sel = SourceSelector(radio.press, lambda s: direct, step_timeout=0.2)
        ref.append(sel)
        sel.source_changed("fm")
        return radio, sel

    async def test_steps_to_target(self):
        radio, sel = await self._setup()
        sel.select("sync-usb")
        await asyncio.sleep(0.2)
        self.assertEqual(radio.source, "sync-usb")
        self.assertEqual(radio.presses, 4)

    async def test_direct_select_presses_nothing(self):
        radio, sel = await self._setup(direct=True)
        sel.select("sync-usb")
        await asyncio.sleep(0.05)
        self.assertEqual(radio.presses, 0)

    async def test_newer_request_does_not_overshoot(self):
        radio, sel = await self._setup()
        sel.select("sync-usb")
        await asyncio.sleep(0.015)          # one press landed, a second one in flight
        sel.select("cd")
        await asyncio.sleep(0.2)
        self.assertEqual(radio.source, "cd")

    async def test_already_there(self):
        radio, sel = await self._setup()
        sel.select("fm")
        await asyncio.sleep(0.05)
        self.assertEqual(radio.presses, 0)


if __name__ == "__main__":
    unittest.main()
