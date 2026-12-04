"""Volume (plan §7, Volume): the radio's level, the call volume, and nav / Siri levels on the Pi.

- The radio's level comes from the car (MS-CAN once decoded, or the shell reading the factory
  volume popup off the captured picture). Each change the driver makes opens the volume popup
  on our screens.
- Calls have their own radio level: a call starts at the last level used during a call, a change
  during a call becomes the new call level, and the music level comes back when it ends. Glue
  moves the radio there with Vol presses, one at a time, each confirmed by the next reading.
- Nav prompts and Siri are set relative to the main level, on the Pi (FastCarPlay's per-stream
  gain): nav = the aux stream, Siri = the main stream while Siri is active. 1.0 = as loud as the
  music; they can only be quieter.
- The popup's main slider moves the radio the same way, with Vol presses.

Pure: takes readings, events and the clock, returns commands:
  ("press", "vol-up" | "vol-down")      to the I/O node (synthetic wheel press)
  ("gain", "main" | "aux", value)       to FastCarPlay
  ("popup", {...})                      to the shell (show / refresh the volume popup)
  ("save",)                             the remembered levels changed
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

PRESS_TIMEOUT = 0.4       # s to wait for a press to show up as a new reading
MAX_MISSES = 3            # presses with no reading before giving up on a target


@dataclass
class Volume:
    max_level: int = 30
    level: Optional[int] = None          # the radio's current level
    music_level: Optional[int] = None    # last level outside a call
    call_level: Optional[int] = None     # last level during a call (saved)
    nav: float = 1.0                     # relative to the main level (saved)
    siri: float = 1.0
    in_call: bool = False
    siri_active: bool = False

    target: Optional[int] = None
    press_sent_at: Optional[float] = None
    misses: int = 0

    # -- saved state --

    def saved(self) -> dict:
        return {"call_level": self.call_level, "nav": self.nav, "siri": self.siri}

    def load(self, data: dict) -> None:
        if isinstance(data.get("call_level"), int):
            self.call_level = data["call_level"]
        for k in ("nav", "siri"):
            if isinstance(data.get(k), (int, float)):
                setattr(self, k, min(1.0, max(0.0, float(data[k]))))

    def start(self) -> list:
        """Glue start: FastCarPlay's gains to the saved levels."""
        return [("gain", "aux", self.nav), ("gain", "main", 1.0)]

    # -- readings from the car --

    def on_level(self, level: int, now: float) -> list:
        out: list = []
        level = max(0, min(self.max_level, int(level)))
        if level == self.level:
            return out
        self.level = level
        if self.target is not None:
            # Our own press landing: keep stepping until the target is reached.
            self.press_sent_at = None
            self.misses = 0
            if level == self.target:
                self.target = None
            else:
                self._press(now, out)
            out.append(("popup", self.popup(show=False)))   # refresh if open, don't open
            return out
        # The driver turned it (knob, wheel, or our popup's own presses already finished).
        if self.in_call:
            if level != self.call_level:
                self.call_level = level
                out.append(("save",))
        else:
            self.music_level = level
        out.append(("popup", self.popup()))
        return out

    def tick(self, now: float) -> list:
        out: list = []
        if self.target is None or self.press_sent_at is None:
            return out
        if now - self.press_sent_at >= PRESS_TIMEOUT:
            self.misses += 1
            if self.misses >= MAX_MISSES:
                self.target = None           # the radio isn't answering: leave it be
                self.press_sent_at = None
            else:
                self._press(now, out)
        return out

    def _press(self, now: float, out: list) -> None:
        if self.level is None or self.target is None or self.level == self.target:
            self.target = None
            return
        out.append(("press", "vol-up" if self.target > self.level else "vol-down"))
        self.press_sent_at = now

    def _go_to(self, target: Optional[int], now: float, out: list) -> None:
        if target is None or self.level is None:
            return
        self.target = max(0, min(self.max_level, target))
        self.misses = 0
        self._press(now, out)

    # -- phone audio --

    def call(self, start: bool, now: float) -> list:
        out: list = []
        if start == self.in_call:
            return out
        self.in_call = start
        if start:
            if self.level is not None and self.target is None:
                self.music_level = self.level
            self._go_to(self.call_level, now, out)
        else:
            self._go_to(self.music_level, now, out)
        return out

    def siri_on(self, active: bool) -> list:
        self.siri_active = active
        return [("gain", "main", self.siri if active else 1.0)]

    # -- the popup --

    def popup(self, show: bool = True) -> dict:
        """show=False: update an open popup without opening it (our own steps)."""
        return {"level": self.level, "max": self.max_level, "call": self.in_call,
                "nav": self.nav, "siri": self.siri, "show": show}

    def set_main(self, level: int, now: float) -> list:
        out: list = []
        self._go_to(int(level), now, out)
        return out

    def set_relative(self, which: str, value: float) -> list:
        if which not in ("nav", "siri"):
            return []
        value = min(1.0, max(0.0, float(value)))
        setattr(self, which, value)
        out: list = [("save",), ("popup", self.popup())]
        if which == "nav":
            out.append(("gain", "aux", value))
        elif self.siri_active:
            out.append(("gain", "main", value))
        return out
