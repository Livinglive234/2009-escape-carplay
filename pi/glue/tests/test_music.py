"""The two players behind SYNC: the phone (CarPlay / Android Auto) and the Pi's own."""

import tempfile
import unittest

from glue import state
from glue.links.ipod import IDLE_TITLE, Ipod
from glue.main import Glue, sim_config


class TwoPlayers(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.g = Glue(sim_config(self.dir.name))
        self.keys, self.shell_msgs, self.tracks = [], [], []
        self.g.fcp.key = self.keys.append
        self.g.shell.notify = lambda t, **f: self.shell_msgs.append((t, f))
        self.g.ipod.server.send = lambda msg, keep=True: self.tracks.append(msg)

    async def asyncTearDown(self):
        self.dir.cleanup()

    def pi(self, playing, title="Song"):
        self.g._pi_music({"t": "music", "title": title, "artist": "Band", "album": "LP",
                          "duration_ms": 1000, "position_ms": 0, "playing": playing})

    async def test_sync_keys_follow_the_active_player(self):
        self.g._sync_key("next")
        self.assertEqual(self.keys, ["next"])                    # phone by default
        self.pi(True)
        self.g._sync_key("play-toggle")
        self.g._sync_key("previous")
        self.assertEqual(self.shell_msgs, [("music-key", {"key": "toggle"}),
                                           ("music-key", {"key": "prev"})])
        self.assertEqual(self.tracks[-1]["title"], "Song")

    async def test_pi_start_pauses_phone_and_selects_sync(self):
        self.g._fastcarplay_msg({"event": "audio", "kind": "media", "start": True})
        self.pi(True)
        self.assertEqual(self.keys, ["pause"])
        self.assertEqual(self.g.queue.get_nowait(), state.MusicPlaying(True))

    async def test_phone_start_pauses_pi_and_takes_sync(self):
        self.pi(True)
        self.g._fastcarplay_msg({"event": "media", "json": '{"MediaSongName":"Phone song"}'})
        self.assertEqual(self.tracks[-1]["title"], "Song")       # phone's track kept aside
        self.g._fastcarplay_msg({"event": "audio", "kind": "media", "start": True})
        self.assertEqual(self.shell_msgs, [("music-pause", {})])
        self.assertEqual(self.g.ipod.active, "phone")
        self.assertEqual(self.tracks[-1]["title"], "Phone song")


class IpodSources(unittest.TestCase):
    def test_pi_track_defaults(self):
        ipod = Ipod("/nonexistent/ipod.sock", on_key=lambda k: None)
        sent = []
        ipod.server.send = lambda msg, keep=True: sent.append(msg)
        ipod.set_active("pi")
        self.assertEqual(sent[-1]["title"], IDLE_TITLE)
        ipod.pi_track({"title": "", "playing": True})
        self.assertEqual(sent[-1]["title"], IDLE_TITLE)
        self.assertTrue(sent[-1]["playing"])


class BrainMusic(unittest.TestCase):
    def test_pi_music_selects_sync_usb(self):
        b = state.Brain()
        b.source = "fm"
        self.assertEqual(b.handle(state.MusicPlaying(True)), [state.SelectSource("sync-usb")])
        self.assertEqual(b.handle(state.MusicPlaying(True)), [])


if __name__ == "__main__":
    unittest.main()
