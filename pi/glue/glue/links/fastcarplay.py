"""FastCarPlay: control socket (phones, audio events) and the key pipe."""

from __future__ import annotations

import asyncio
import collections
import errno
import logging
import os
from typing import Callable, Optional

from .. import state
from .jsonlines import JsonLink

log = logging.getLogger(__name__)

# Byte values written to the key pipe; must match the key-* settings in FastCarPlay's
# settings.txt (see pi/system/fastcarplay-settings.txt).
KEYS = {"siri": 115, "play": 93, "pause": 91, "play-toggle": 112, "next": 46, "previous": 44,
        "call-accept": 97, "call-reject": 114, "home": 104}


class PhoneTracker:
    """Turns FastCarPlay's events into state-machine events (pure, unit-tested)."""

    def __init__(self) -> None:
        self.connected = False

    def events(self, msg: dict) -> list:
        ev = msg.get("event")
        out: list = []
        if ev == "status":
            phone = bool(msg.get("phone")) and bool(msg.get("dongle", True))
            if phone and not self.connected:
                self.connected = True
                method = str(msg.get("method", "")).lower()
                kind = "android-auto" if "android" in method else "carplay"
                out.append(state.PhoneConnected(name=msg.get("name", ""), kind=kind,
                                                wired=msg.get("wifi", 1) == 0))
            elif not phone and self.connected:
                self.connected = False
                out.append(state.PhoneDisconnected())
        elif (ev == "phone" and msg.get("connected") is False) or \
                (ev == "dongle" and msg.get("online") is False):
            if self.connected:
                self.connected = False
                out.append(state.PhoneDisconnected())
        elif ev == "audio" and msg.get("kind") in ("call", "nav", "siri"):
            out.append(state.AudioEvent(kind=msg["kind"], start=bool(msg.get("start"))))
        return out

    def reset(self) -> list:
        """FastCarPlay went away: any phone is gone with it."""
        if self.connected:
            self.connected = False
            return [state.PhoneDisconnected()]
        return []


class FastCarPlay:
    def __init__(self, socket_path: str, key_pipe: str, emit: Callable[[object], None],
                 on_up: Optional[Callable[[], None]] = None,
                 on_raw: Optional[Callable[[dict], None]] = None):
        self.key_pipe = key_pipe
        self.emit = emit
        self.tracker = PhoneTracker()
        self.on_raw = on_raw
        self.link = JsonLink("fastcarplay", socket_path, self._on_line,
                             on_up=on_up, on_down=self._on_down)
        self._keys: collections.deque[int] = collections.deque()
        self._key_task: Optional[asyncio.Task] = None

    async def run(self) -> None:
        await self.link.run()

    def _on_line(self, msg: dict) -> None:
        if "ok" in msg and msg.get("ok") is False:
            log.warning("fastcarplay: %s failed: %s", msg.get("cmd"), msg.get("error"))
        if self.on_raw:
            self.on_raw(msg)
        for ev in self.tracker.events(msg):
            self.emit(ev)

    def _on_down(self) -> None:
        for ev in self.tracker.reset():
            self.emit(ev)

    def command(self, cmd: str, **args) -> bool:
        return self.link.send({"cmd": cmd, **args})

    # FastCarPlay closes and reopens the FIFO after each writer, so a write can find no reader
    # for a moment (ENXIO). Keys are queued and retried briefly, in order.
    KEY_RETRIES = 25
    KEY_RETRY_DELAY = 0.02

    def key(self, name: str) -> None:
        code = KEYS.get(name)
        if code is None:
            log.warning("no key byte for %s", name)
            return
        self._keys.append(code)
        if self._key_task is None or self._key_task.done():
            self._key_task = asyncio.get_running_loop().create_task(self._send_keys())

    async def _send_keys(self) -> None:
        while self._keys:
            code = self._keys[0]
            for _ in range(self.KEY_RETRIES):
                if self._write_key(code):
                    break
                await asyncio.sleep(self.KEY_RETRY_DELAY)
            else:
                log.warning("key pipe: no reader, dropped key %d", code)
            self._keys.popleft()

    def _write_key(self, code: int) -> bool:
        try:
            fd = os.open(self.key_pipe, os.O_WRONLY | os.O_NONBLOCK)
        except OSError as e:
            if e.errno not in (errno.ENXIO, errno.ENOENT):
                log.warning("key pipe: %s", e)
            return False
        try:
            os.write(fd, bytes([code]))
            return True
        except OSError as e:
            log.warning("key pipe: %s", e)
            return False
        finally:
            os.close(fd)
