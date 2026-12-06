import asyncio
import json
import os
import tempfile
import unittest

from glue import state
from glue.links.fastcarplay import FastCarPlay, PhoneTracker
from glue.links.ionode import IoNode, node_events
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
    async def _setup(self, direct=False, direct_works=True, order=None):
        ref, self.failed = [], []
        radio = FakeRadio(ref)
        if order:
            radio.ORDER = order

        def select_direct(target):
            if direct and direct_works:
                asyncio.get_running_loop().call_later(
                    0.01, lambda: ref[0].source_changed(target))
            return direct

        sel = SourceSelector(radio.press, select_direct, on_fail=self.failed.append,
                             max_presses=3, step_timeout=0.05)
        ref.append(sel)
        sel.source_changed("fm")
        return radio, sel

    async def test_gives_up_and_reports(self):
        radio, sel = await self._setup(order=["fm", "am", "cd", "siriusxm", "sync-usb"])
        sel.select("sync-usb")              # 4 presses needed, only 3 allowed
        await asyncio.sleep(0.3)
        self.assertEqual(self.failed, ["sync-usb"])

    async def test_unconfirmed_direct_falls_back_to_presses(self):
        radio, sel = await self._setup(direct=True, direct_works=False)
        sel.select("am")
        await asyncio.sleep(0.2)
        self.assertEqual(radio.source, "am")
        self.assertEqual(radio.presses, 1)

    async def test_cancel_stops_pressing(self):
        radio, sel = await self._setup()
        sel.select("sync-usb")
        await asyncio.sleep(0.005)
        sel.cancel()
        await asyncio.sleep(0.2)
        self.assertEqual(radio.presses, 1)
        self.assertEqual(self.failed, [])

    async def test_steps_to_target(self):
        radio, sel = await self._setup()
        sel.select("cd")
        await asyncio.sleep(0.2)
        self.assertEqual(radio.source, "cd")
        self.assertEqual(radio.presses, 2)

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


class FakeLink:
    def __init__(self):
        self.sent, self.up = [], True

    def send(self, obj):
        self.sent.append(obj)
        return True


class IoNodeReconnect(unittest.IsolatedAsyncioTestCase):
    async def test_state_replayed_on_reconnect(self):
        node = IoNode("/nonexistent", lambda ev: None, lambda: 0.0)
        node.link = FakeLink()
        node.start_heartbeat()
        node.send("mux", to="pi")
        node.send("touch", to="pi")
        node.send("mux", to="radio")
        node.press("media")                  # a one-off, not replayed
        node.link.sent.clear()
        node._on_up()
        self.assertEqual(node.link.sent, [{"t": "hello", "v": 1}, {"t": "ready"},
                                          {"t": "mux", "to": "radio"},
                                          {"t": "touch", "to": "pi"}])
        node._hb.cancel()


class KeyPipe(unittest.IsolatedAsyncioTestCase):
    async def test_key_waits_for_a_reader(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "keys")
            os.mkfifo(path)
            fcp = FastCarPlay(os.path.join(d, "sock"), path, lambda ev: None)
            fcp.key("siri")                  # no reader yet: queued and retried
            fcp.key("home")
            await asyncio.sleep(0.05)
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            try:
                await asyncio.sleep(0.1)
                self.assertEqual(os.read(fd, 10), bytes([115, 104]))
            finally:
                os.close(fd)


class CompositorFocus(unittest.IsolatedAsyncioTestCase):
    async def test_retries_then_gives_up_and_newer_wins(self):
        from glue.links.compositor import Compositor
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "calls")
            script = os.path.join(d, "focus.sh")
            with open(script, "w") as f:
                f.write(f'#!/bin/sh\necho "$1" >> {log}\n[ "$1" = app_id:escapi-shell ]\n')
            os.chmod(script, 0o755)
            c = Compositor([script])
            c.RETRIES, c.RETRY_DELAY = 3, 0.01
            c.focus("carplay")
            await asyncio.sleep(0.5)
            c.focus("shell")
            await asyncio.sleep(0.3)
            with open(log) as f:
                calls = f.read().split()
            self.assertEqual(calls, ["app_id:fastcarplay"] * 3 + ["app_id:escapi-shell"])
            self.assertEqual(c.window, "shell")

    async def test_sim_and_missing_tool(self):
        from glue.links.compositor import Compositor
        Compositor(None).focus("carplay")
        c = Compositor(["/nonexistent/wlrctl"])
        c.focus("shell")
        await asyncio.sleep(0.1)


class IpodLink(unittest.IsolatedAsyncioTestCase):
    def test_now_playing_merges_fields(self):
        from glue.links.ipod import IDLE_TITLE, NowPlaying
        n = NowPlaying()
        self.assertEqual(n.track["title"], IDLE_TITLE)
        self.assertTrue(n.media('{"MediaSongName":"Song","MediaSongDuration":200000}'))
        self.assertTrue(n.media('{"MediaArtistName":"Band"}'))
        self.assertFalse(n.media('{"MediaSongPlayTime":5000}'))      # position alone: no resend
        self.assertEqual(n.track["position_ms"], 5000)
        self.assertFalse(n.media("not json"))
        self.assertEqual((n.track["title"], n.track["artist"], n.track["duration_ms"]),
                         ("Song", "Band", 200000))
        self.assertTrue(n.set_playing(True))
        n.clear()
        self.assertEqual(n.track["title"], IDLE_TITLE)

    async def test_keys_and_track_over_socket(self):
        from glue.links.ipod import Ipod
        keys = []
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ipod.sock")
            ipod = Ipod(path, on_key=keys.append)
            task = asyncio.create_task(ipod.run())
            await asyncio.sleep(0.05)
            r, w = await asyncio.open_unix_connection(path)
            self.assertEqual(json.loads(await r.readline())["t"], "hello")
            self.assertEqual(json.loads(await r.readline())["title"], "EscaPi")   # replayed
            ipod.media('{"MediaSongName":"Song"}')
            self.assertEqual(json.loads(await r.readline())["title"], "Song")
            for k in ("toggle", "prev", "bogus"):
                w.write((json.dumps({"t": "key", "key": k}) + "\n").encode())
            await w.drain()
            await asyncio.sleep(0.05)
            self.assertEqual(keys, ["play-toggle", "previous"])
            w.close()
            task.cancel()


if __name__ == "__main__":
    unittest.main()


class ConsoleRadarNode(unittest.TestCase):
    def test_radar_node_on_the_console_port_stays_on_the_pi(self):
        from glue.links.ionode import node_events
        from glue.state import Brain, PiReady, ShellButton, UsbDetect, SetUsb, USB_PI
        ev = node_events({"t": "usb-detect", "vid": 0x303A, "pid": 0x1001}, 0)[0]
        self.assertEqual(ev.kind, "radar")
        b = Brain()
        b.handle(PiReady())
        b.handle(ShellButton("home"))
        out = b.handle(ev)
        self.assertEqual(b.usb, USB_PI)
        self.assertFalse(any(isinstance(c, SetUsb) for c in out))
        self.assertEqual(node_events({"t": "usb-detect", "vid": 0x05AC}, 0)[0].kind, "phone")
