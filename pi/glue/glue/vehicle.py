"""The car's state for our screens (plan §14): doors, speed, tyre pressures, locks, gauges.

Values arrive from several places, all as plain updates:
- MS-CAN broadcasts, decoded by `candecode` from the I/O node's `can` frames (doors, speed...),
- the I/O node's own `car` messages (the fakes use these; decoded-in-firmware values would too),
- the OBD poller (`obd.py`) for gauges, and the Maestro-style requests for TPMS once known.

`Vehicle.update(dict)` returns the state-machine events the change implies (doors, speed);
`snapshot()` is what the shell's Car and Gauges pages show.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from . import state

DOORS = ("fl", "fr", "rl", "rr", "liftgate", "glass", "hood")
WHEELS = ("fl", "fr", "rl", "rr")


@dataclass
class Vehicle:
    doors: frozenset = frozenset()
    speed_kph: Optional[float] = None
    tpms: dict = field(default_factory=dict)        # wheel -> {"psi": float, "temp_c": float?}
    locked: Optional[bool] = None
    gauges: dict = field(default_factory=dict)      # name -> number (rpm, coolant_c, ...)

    def update(self, data: dict) -> list:
        events: list = []
        if "doors" in data:
            doors = frozenset(d for d in data["doors"] if d in DOORS)
            if doors != self.doors:
                self.doors = doors
                events.append(state.CarDoors(doors))
        if isinstance(data.get("speed_kph"), (int, float)):
            kph = round(float(data["speed_kph"]), 1)
            if kph != self.speed_kph:
                self.speed_kph = kph
                events.append(state.CarSpeed(kph))
        if isinstance(data.get("tpms"), dict):
            for wheel, v in data["tpms"].items():
                if wheel in WHEELS and isinstance(v, dict):
                    self.tpms[wheel] = {k: float(x) for k, x in v.items()
                                        if k in ("psi", "temp_c") and isinstance(x, (int, float))}
        if isinstance(data.get("locked"), bool):
            self.locked = data["locked"]
        if isinstance(data.get("gauges"), dict):
            for name, v in data["gauges"].items():
                if isinstance(v, (int, float)):
                    self.gauges[name] = v
        return events

    def snapshot(self) -> dict:
        # Copies, so a caller can compare one snapshot with the next.
        return {"doors": sorted(self.doors), "speed_kph": self.speed_kph,
                "tpms": {w: dict(v) for w, v in self.tpms.items()},
                "locked": self.locked, "gauges": dict(self.gauges)}
