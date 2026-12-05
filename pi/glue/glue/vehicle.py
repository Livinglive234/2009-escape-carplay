"""The car's state for our screens (plan §14): doors, speed, tire pressures, locks, lights, gauges.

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
# Lights, as the car reports them (GEM on MS-CAN; brake maybe HS-CAN or a wired input): parking
# lamps, low and high beam, fogs, brake, reverse, and the turn signals (on while the stalk or
# hazards are on; the shell does the flashing). Hazards = both turn signals. dome: the interior
# lights are on (from the GEM on MS-CAN if it's there, else a wired I/O node input).
LAUNCH_PEDAL_PCT = 75.0     # accelerator travel for the launch screen (with the brake held, stopped)
LIGHTS = ("park", "low", "high", "fog", "brake", "reverse", "turn_l", "turn_r", "dome")


@dataclass
class Vehicle:
    doors: frozenset = frozenset()
    speed_mph: Optional[float] = None
    tpms: dict = field(default_factory=dict)        # wheel -> {"psi": float, "temp_f": float?}
    locked: Optional[bool] = None
    lights: dict = field(default_factory=dict)      # name (LIGHTS) -> bool
    launch_hold: bool = False
    gauges: dict = field(default_factory=dict)      # name -> number (rpm, coolant_f, ...)

    def update(self, data: dict) -> list:
        events: list = []
        if "doors" in data:
            doors = frozenset(d for d in data["doors"] if d in DOORS)
            if doors != self.doors:
                self.doors = doors
                events.append(state.CarDoors(doors))
        if isinstance(data.get("speed_mph"), (int, float)):
            mph = round(float(data["speed_mph"]), 1)
            if mph != self.speed_mph:
                self.speed_mph = mph
                events.append(state.CarSpeed(mph))
        if isinstance(data.get("tpms"), dict):
            for wheel, v in data["tpms"].items():
                if wheel in WHEELS and isinstance(v, dict):
                    self.tpms[wheel] = {k: float(x) for k, x in v.items()
                                        if k in ("psi", "temp_f") and isinstance(x, (int, float))}
        if isinstance(data.get("locked"), bool):
            self.locked = data["locked"]
        if isinstance(data.get("lights"), dict):
            was_reverse = bool(self.lights.get("reverse"))
            for name, on in data["lights"].items():
                if name in LIGHTS and isinstance(on, bool):
                    self.lights[name] = on
            if bool(self.lights.get("reverse")) != was_reverse:
                events.append(state.CarReverse(bool(self.lights.get("reverse"))))
        if isinstance(data.get("gauges"), dict):
            for name, v in data["gauges"].items():
                if isinstance(v, (int, float)):
                    self.gauges[name] = v
        hold = bool(self.lights.get("brake"))             and (self.gauges.get("pedal_pct") or 0) >= LAUNCH_PEDAL_PCT             and (self.speed_mph or 0) < 3
        if hold != self.launch_hold:
            self.launch_hold = hold
            events.append(state.LaunchHold(hold))
        return events

    def snapshot(self) -> dict:
        # Copies, so a caller can compare one snapshot with the next.
        return {"doors": sorted(self.doors), "speed_mph": self.speed_mph,
                "tpms": {w: dict(v) for w, v in self.tpms.items()},
                "locked": self.locked, "lights": dict(self.lights), "gauges": dict(self.gauges)}
