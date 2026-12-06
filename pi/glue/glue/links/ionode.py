"""The I/O node (ESP32-S3) over USB serial: JSON lines, see docs/pi-software.md §3."""

from __future__ import annotations

import asyncio
import logging
from typing import Callable

from .. import state
from .jsonlines import JsonLink

log = logging.getLogger(__name__)

APPLE_VID = 0x05AC
ESPRESSIF_VID = 0x303A
PROTOCOL = 1

# Messages that set a switch or a mode on the node. The node returns everything to stock when
# its link drops, so the last of each is sent again on reconnect.
STATE_MESSAGES = ("mux", "touch", "usb", "phone")


def node_events(msg: dict, now: float) -> list:
    """I/O node message -> state-machine events (pure, unit-tested)."""
    t = msg.get("t")
    if t == "ign":
        return [state.Ignition(on=bool(msg.get("on")))]
    if t == "wheel":
        if msg.get("ev") == "combo":
            return [state.WheelCombo()]
        if msg.get("ev") == "hold" and msg.get("button") == "voice":
            return [state.VoiceHold()]
        if msg.get("ev") == "down" and msg.get("button") in ("voice", "phone"):
            return [state.SyncLead(now=now, reason="wheel-" + msg["button"])]
        return []
    if t == "source":
        return [state.SourceChanged(source=str(msg.get("source")))]
    if t == "usb-detect":
        vid = int(msg.get("vid", 0))
        # Espressif's built-in USB (303a:1001): a radar node, e.g. the hunting antenna plugged
        # into the console port. It stays on the Pi hub; glue's radar finds it.
        kind = ("phone" if vid == APPLE_VID or msg.get("android")
                else "radar" if vid == ESPRESSIF_VID and int(msg.get("pid", 0)) == 0x1001
                else str(msg.get("class", "other")))
        return [state.UsbDetect(kind=kind, now=now)]
    if t == "shutdown":
        return [state.KeyOffWaitOver()]
    if t == "rap" and msg.get("on") is False:
        return [state.RapEnded()]
    return []


class IoNode:
    def __init__(self, path: str, emit: Callable[[object], None], now: Callable[[], float]):
        self.emit, self.now = emit, now
        self.link = JsonLink("io-node", path, self._on_line, on_up=self._on_up,
                             on_down=self._on_down)
        self.ready = False
        self._hb: asyncio.Task | None = None
        self.listeners: list[Callable[[dict], None]] = []   # raw messages (e.g. ftouch)
        self.last: dict[str, dict] = {}     # last state message of each type, for reconnects

    async def run(self) -> None:
        await self.link.run()

    def _on_up(self) -> None:
        self.link.send({"t": "hello", "v": PROTOCOL})
        if self.ready:
            self.link.send({"t": "ready"})
        for msg in self.last.values():
            self.link.send(msg)

    def _on_down(self) -> None:
        pass   # the node falls back to stock on its own when the heartbeat stops

    def _on_line(self, msg: dict) -> None:
        if msg.get("t") == "hello" and msg.get("v") != PROTOCOL:
            log.error("io-node protocol %s, glue speaks %s", msg.get("v"), PROTOCOL)
        for listener in self.listeners:
            listener(msg)
        for ev in node_events(msg, self.now()):
            self.emit(ev)

    def start_heartbeat(self) -> None:
        self.ready = True
        self.link.send({"t": "ready"})
        if self._hb is None:
            self._hb = asyncio.get_running_loop().create_task(self._heartbeat())

    async def _heartbeat(self) -> None:
        while True:
            self.link.send({"t": "hb"})
            await asyncio.sleep(0.25)

    def send(self, t: str, **fields) -> None:
        msg = {"t": t, **fields}
        if t in STATE_MESSAGES:
            self.last[t] = msg
        self.link.send(msg)

    def press(self, button: str, ms: int = 150) -> None:
        self.send("wheel", button=button, ms=ms)
