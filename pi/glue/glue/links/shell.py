"""The shell (Qt/QML UI). Glue is the server; the shell connects to a Unix socket.

Shell -> glue: hello, ready, button {name}, phone {action, address}, ford-boot-done,
               sync-screen {on, screen}, music {title, artist, album, duration_ms,
               position_ms, playing}, setting {name, value},
               volume-set {main | nav | siri}, volume-level {level} (from the capture),
               wifi {action: scan|connect|disconnect|forget, uuid},
               desktop {action: status|set|unlock|change, code, new}, hv {action: watch, on}
Glue -> shell: page {name}, overlay {on}, status {...}, phones {...}, music-key {key},
               music-pause, settings {values, nav_available, version},
               volume {level, max, call, nav, siri} (open / refresh the volume popup),
               wifi {networks, scanning, busy, error, ip},
               desktop {passcode_set, error, locked_for, ok},
               hv {configured, source, missing, values, car_on, history?}
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Callable, Optional

from .. import state

log = logging.getLogger(__name__)

PROTOCOL = 1


def shell_events(msg: dict, now: float) -> list:
    """Shell message -> state-machine events (pure, unit-tested)."""
    t = msg.get("t")
    if t == "button" and isinstance(msg.get("name"), str):
        return [state.ShellButton(msg["name"])]
    if t == "ford-boot-done":
        return [state.FordBootDone(now=now)]
    if t == "sync-screen":
        return [state.SyncScreen(on=bool(msg.get("on")))]
    if t == "sync-button":
        return [state.SyncButtonTap()]
    return []


class Shell:
    def __init__(self, path: str, emit: Callable[[object], None], now: Callable[[], float],
                 on_ready: Callable[[], None], on_phone_action: Callable[[dict], None],
                 on_music: Optional[Callable[[dict], None]] = None):
        self.path, self.emit, self.now = path, emit, now
        self.on_ready, self.on_phone_action = on_ready, on_phone_action
        self.on_music = on_music
        self.on_setting: Optional[Callable[[dict], None]] = None
        self.on_dtc: Optional[Callable[[dict], None]] = None
        self.on_volume: Optional[Callable[[dict], None]] = None
        self.on_wifi: Optional[Callable[[dict], None]] = None
        self.on_desktop: Optional[Callable[[dict], None]] = None
        self.on_hv: Optional[Callable[[dict], None]] = None
        self.on_park_cal: Optional[Callable[[dict], None]] = None
        self.on_radar: Optional[Callable[[dict], None]] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self.ready = False
        self.last: dict[str, dict] = {}       # last message of each type, replayed on connect

    async def run(self) -> None:
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        server = await asyncio.start_unix_server(self._client, self.path)
        async with server:
            await server.serve_forever()

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._writer is not None:
            log.warning("second shell connection; replacing the first")
            self._writer.close()
        self._writer = writer
        log.info("shell connected")
        self._write({"t": "hello", "v": PROTOCOL})
        for msg in self.last.values():
            self._write(msg)
        try:
            while line := await reader.readline():
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                self._on_line(msg)
        except OSError:
            pass
        finally:
            if self._writer is writer:
                self._writer = None
            log.info("shell disconnected")

    def _on_line(self, msg: dict) -> None:
        t = msg.get("t")
        if t == "hello" and msg.get("v") != PROTOCOL:
            log.error("shell protocol %s, glue speaks %s", msg.get("v"), PROTOCOL)
        elif t == "ready":
            self.ready = True
            self.on_ready()
        elif t == "phone":
            self.on_phone_action(msg)
        elif t == "music" and self.on_music:
            self.on_music(msg)
        elif t == "setting" and self.on_setting:
            self.on_setting(msg)
        elif t == "dtc" and self.on_dtc:
            self.on_dtc(msg)
        elif t == "wifi" and self.on_wifi:
            self.on_wifi(msg)
        elif t == "radar" and self.on_radar:
            self.on_radar(msg)
        elif t == "park-cal" and self.on_park_cal:
            self.on_park_cal(msg)
        elif t == "hv" and self.on_hv:
            self.on_hv(msg)
        elif t == "desktop" and self.on_desktop:
            self.on_desktop(msg)
        elif t in ("volume-set", "volume-level") and self.on_volume:
            self.on_volume(msg)
        for ev in shell_events(msg, self.now()):
            self.emit(ev)

    def send(self, t: str, **fields) -> None:
        msg = {"t": t, **fields}
        self.last[t] = msg
        self._write(msg)

    def notify(self, t: str, **fields) -> None:
        """A one-off message, not replayed to a shell that connects later."""
        self._write({"t": t, **fields})

    def _write(self, msg: dict) -> None:
        if self._writer is not None:
            self._writer.write((json.dumps(msg, separators=(",", ":")) + "\n").encode())
