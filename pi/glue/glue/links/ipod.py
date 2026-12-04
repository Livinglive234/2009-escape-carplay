"""The iPod client (oandrew/ipod fork): SYNC's side of the emulated iPod.

Glue is the server on a Unix socket; the client connects once /dev/iap0 is up.
Client -> glue: hello {v}, key {key: play|pause|toggle|next|prev}, sync {playing: bool}
                (SYNC started or stopped playback from the iPod).
Glue -> client: track {title, artist, album, duration_ms, position_ms, playing}: what SYNC and
                the top display show. SYNC may refuse an iPod with no track, so there is always
                one: the app's name when nothing is known.
"""

from __future__ import annotations

import json
import logging
from typing import Callable, Optional

from .jsonlines import JsonServer

log = logging.getLogger(__name__)

PROTOCOL = 1
IDLE_TITLE = "EscaPi"

# SYNC's keys -> FastCarPlay key-pipe names (glue.links.fastcarplay.KEYS)
KEY_MAP = {"play": "play", "pause": "pause", "toggle": "play-toggle", "next": "next",
           "prev": "previous"}


class NowPlaying:
    """Merges the phone's media messages (fields can come one at a time) into one track."""

    FIELDS = {"MediaSongName": "title", "MediaArtistName": "artist", "MediaAlbumName": "album",
              "MediaSongDuration": "duration_ms", "MediaSongPlayTime": "position_ms"}

    def __init__(self) -> None:
        self.clear()

    def clear(self) -> None:
        self.track = {"title": IDLE_TITLE, "artist": "", "album": "", "duration_ms": 0,
                      "position_ms": 0, "playing": False}

    def set(self, title: str, artist: str, album: str, duration_ms: int, position_ms: int,
            playing: bool) -> bool:
        """The Pi's own player. Returns True if anything but the position changed."""
        before = {k: v for k, v in self.track.items() if k != "position_ms"}
        self.track = {"title": title or IDLE_TITLE, "artist": artist, "album": album,
                      "duration_ms": max(0, int(duration_ms)),
                      "position_ms": max(0, int(position_ms)), "playing": bool(playing)}
        return {k: v for k, v in self.track.items() if k != "position_ms"} != before

    def media(self, raw: str) -> bool:
        """A FastCarPlay `media` event's JSON text. Returns True if the shown track changed
        (title, artist, album or duration; the position alone doesn't count)."""
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return False
        if not isinstance(data, dict):
            return False
        before = {k: v for k, v in self.track.items() if k != "position_ms"}
        for src, dst in self.FIELDS.items():
            if src not in data:
                continue
            v = data[src]
            if not dst.endswith("_ms"):
                self.track[dst] = str(v)
            elif isinstance(v, (int, float)):
                self.track[dst] = int(v)
        if not self.track["title"]:
            self.track["title"] = IDLE_TITLE
        return {k: v for k, v in self.track.items() if k != "position_ms"} != before

    def set_playing(self, playing: bool) -> bool:
        changed = self.track["playing"] != playing
        self.track["playing"] = playing
        return changed


class Ipod:
    """`on_key` gets SYNC's keys as FastCarPlay key names. Two players feed SYNC: the phone
    (`media`, `playing`) and the Pi's own (`pi_track`); `active` says whose track SYNC sees."""

    def __init__(self, path: str, on_key: Callable[[str], None],
                 on_sync: Optional[Callable[[bool], None]] = None):
        self.on_key, self.on_sync = on_key, on_sync
        self.phone = NowPlaying()
        self.pi = NowPlaying()
        self.active = "phone"
        self.server = JsonServer("ipod", path, self._on_line, hello={"t": "hello", "v": PROTOCOL})
        self.send_track()

    async def run(self) -> None:
        await self.server.run()

    def _on_line(self, msg: dict) -> None:
        t = msg.get("t")
        if t == "hello" and msg.get("v") != PROTOCOL:
            log.error("ipod client protocol %s, glue speaks %s", msg.get("v"), PROTOCOL)
        elif t == "key" and msg.get("key") in KEY_MAP:
            self.on_key(KEY_MAP[msg["key"]])
        elif t == "sync" and self.on_sync:
            self.on_sync(bool(msg.get("playing")))

    def media(self, raw: str) -> None:
        if self.phone.media(raw) and self.active == "phone":
            self.send_track()

    def playing(self, playing: bool) -> None:
        if self.phone.set_playing(playing) and self.active == "phone":
            self.send_track()

    def phone_gone(self) -> None:
        self.phone.clear()
        if self.active == "phone":
            self.send_track()

    def pi_track(self, msg: dict) -> None:
        changed = self.pi.set(str(msg.get("title", "")), str(msg.get("artist", "")),
                              str(msg.get("album", "")), msg.get("duration_ms") or 0,
                              msg.get("position_ms") or 0, bool(msg.get("playing")))
        if changed and self.active == "pi":
            self.send_track()

    def set_active(self, who: str) -> None:
        if who != self.active:
            self.active = who
            self.send_track()

    @property
    def now(self) -> NowPlaying:
        return self.pi if self.active == "pi" else self.phone

    def send_track(self) -> None:
        self.server.send({"t": "track", **self.now.track})
