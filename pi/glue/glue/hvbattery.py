"""Hybrid battery health (plan §14): the high-voltage battery's state from its control module
(BECM), the way FORScan reads it, over the OBD-port adapter (ObdCan.ask).

What to ask for is data, not code: `becm.json` lists each value's module, request (Ford mode 22
DIDs, as captured from FORScan) and how to decode the reply. Each entry:

    {"name": "block_v", "req": "7E4", "resp": "7EC", "did": "4801",
     "start": 0, "len": 2, "scale": 0.001, "offset": 0, "signed": false,
     "count": 1, "stride": 2, "every": 1}

- `req` / `resp`: the module's request and reply CAN ids (hex); `did`: the 2-byte DID (hex).
  The request sent is 22 <did>; the reply is 62 <did> <data>, `start` counting from <data>.
- `count` > 1 with `stride`: an array from one reply (block voltages, temperatures).
  The same name in several entries extends one array, in file order.
- `every`: poll every Nth round (temperatures change slowly).
Known names (the page shows what's there, and skips the rest): soc_pct, pack_v, current_a
(positive = discharging), block_v (array), temp_f (array), inlet_f, fan_pct,
min_soc_pct, max_soc_pct, isolation_kohm, charge_limit_kw, discharge_limit_kw.
Units in the file are the units the screen shows: °F, V, A, %. Write scale/offset for that.

From those the module works out the health numbers: block spread (delta, max-min), each
block's difference from the average, temperature spread, and each block's internal resistance
estimated from how its voltage moves with the current (dV/dI over many load changes). A record
of the spread at rest and under load is kept on /data, once a minute while the car is on, for
the trend.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

log = logging.getLogger(__name__)

FAST = 1.0                  # s per round while the battery page is open
SLOW = 60.0                 # s per round otherwise (for the history)
HISTORY_MAX = 5000          # lines kept in the history file
REST_A = 5.0                # |current| under this counts as "at rest"
LOAD_A = 30.0               # |current| over this counts as "under load"
MIN_STEP_A = 10.0           # a current change that big gives a resistance sample


@dataclass(frozen=True)
class Entry:
    name: str
    req: int
    resp: int
    did: int
    start: int = 0
    length: int = 1
    scale: float = 1.0
    offset: float = 0.0
    signed: bool = False
    count: int = 1
    stride: int = 0
    every: int = 1


def load_entries(path: str) -> list:
    """becm.json -> entries; a missing or bad file gives none (the page says so)."""
    try:
        with open(path) as f:
            raw = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        log.error("hv: %s unreadable: %s", path, e)
        return []
    out = []
    for e in raw.get("values", raw if isinstance(raw, list) else []):
        try:
            out.append(Entry(name=e["name"], req=int(str(e["req"]), 16), resp=int(str(e["resp"]), 16),
                             did=int(str(e["did"]), 16), start=int(e.get("start", 0)),
                             length=int(e.get("len", 1)), scale=float(e.get("scale", 1)),
                             offset=float(e.get("offset", 0)), signed=bool(e.get("signed", False)),
                             count=int(e.get("count", 1)), stride=int(e.get("stride", e.get("len", 1))),
                             every=max(1, int(e.get("every", 1)))))
        except (KeyError, ValueError, TypeError) as err:
            log.error("hv: bad entry %s: %s", e, err)
    return out


def request(entry: Entry) -> bytes:
    return bytes([0x22, entry.did >> 8, entry.did & 0xFF])


def decode(entry: Entry, reply: Optional[bytes]) -> Optional[list]:
    """A reply's payload (62 DID data...) -> the entry's values, or None."""
    if not reply or len(reply) < 3 or reply[0] != 0x62 or (reply[1] << 8 | reply[2]) != entry.did:
        return None
    data = reply[3:]
    values = []
    for i in range(entry.count):
        a = entry.start + i * entry.stride
        chunk = data[a:a + entry.length]
        if len(chunk) < entry.length:
            return None
        raw = int.from_bytes(chunk, "big", signed=entry.signed)
        values.append(round(raw * entry.scale + entry.offset, 4))
    return values


def regress(xs: list, ys: list) -> Optional[float]:
    """Least-squares slope of ys on xs, or None."""
    n = len(xs)
    if n < 8:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx < (MIN_STEP_A ** 2) * 2:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx


@dataclass
class Health:
    """The numbers the screen shows, from the latest values and what came before."""
    values: dict = field(default_factory=dict)      # name -> number or list
    samples: list = field(default_factory=list)     # (current_a, [block_v]) for resistance
    resistance: list = field(default_factory=list)  # mΩ per block

    def add(self, values: dict) -> None:
        self.values.update(values)
        blocks, amps = self.values.get("block_v"), self.values.get("current_a")
        if isinstance(blocks, list) and isinstance(amps, (int, float)) and "block_v" in values:
            self.samples.append((float(amps), list(blocks)))
            self.samples = self.samples[-600:]
            self._resistance()

    def _resistance(self) -> None:
        """Each block's internal resistance: its voltage falls by I·R as discharge current
        rises, so R is minus the slope of V on I (needs a spread of currents to mean much)."""
        n = len(self.samples[-1][1])
        same = [s for s in self.samples if len(s[1]) == n]
        xs = [s[0] for s in same]
        out = []
        for b in range(n):
            slope = regress(xs, [s[1][b] for s in same])
            out.append(None if slope is None else round(-slope * 1000, 2))
        self.resistance = out

    def snapshot(self) -> dict:
        v = dict(self.values)
        blocks = [b for b in v.get("block_v") or [] if isinstance(b, (int, float))]
        if blocks:
            mean = sum(blocks) / len(blocks)
            lo, hi = min(blocks), max(blocks)
            v.update(block_mean_v=round(mean, 4), delta_mv=round((hi - lo) * 1000, 1),
                     block_min={"i": blocks.index(lo), "v": lo},
                     block_max={"i": blocks.index(hi), "v": hi},
                     block_dev_mv=[round((b - mean) * 1000, 1) for b in blocks])
        temps = [t for t in v.get("temp_f") or [] if isinstance(t, (int, float))]
        if temps:
            v.update(temp_min_f=min(temps), temp_max_f=max(temps),
                     temp_spread_f=round(max(temps) - min(temps), 1))
        if isinstance(v.get("pack_v"), (int, float)) and isinstance(v.get("current_a"), (int, float)):
            v["power_kw"] = round(v["pack_v"] * v["current_a"] / 1000, 2)
        if any(r is not None for r in self.resistance):
            rs = [r for r in self.resistance if r is not None]
            v.update(resistance_mohm=self.resistance,
                     resistance_mean_mohm=round(sum(rs) / len(rs), 2), resistance_samples=len(self.samples))
        return v


class History:
    """One line a minute on /data: the spread at rest and under load, SOC, temperatures."""

    def __init__(self, path: Optional[str]):
        self.path = path

    def add(self, snap: dict, now: float) -> None:
        if not self.path or "delta_mv" not in snap:
            return
        amps = abs(snap.get("current_a") or 0)
        rec = {"t": int(now), "delta_mv": snap["delta_mv"], "soc_pct": snap.get("soc_pct"),
               "temp_max_f": snap.get("temp_max_f"), "current_a": snap.get("current_a"),
               "state": "rest" if amps < REST_A else "load" if amps > LOAD_A else "light"}
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path, "a") as f:
                f.write(json.dumps(rec) + "\n")
            self._trim()
        except OSError as e:
            log.error("hv history: %s", e)

    def _trim(self) -> None:
        with open(self.path) as f:
            lines = f.readlines()
        if len(lines) > HISTORY_MAX * 1.2:
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                f.writelines(lines[-HISTORY_MAX:])
            os.replace(tmp, self.path)

    def recent(self, n: int = 300) -> list:
        if not self.path:
            return []
        try:
            with open(self.path) as f:
                lines = f.readlines()[-n:]
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out


class HvBattery:
    """Polls the BECM through `ask(req, resp, payload)` (ObdCan.ask, or the sim's fake), fast
    while the battery page is open and once a minute otherwise, and sends `hv` to the shell."""

    def __init__(self, entries: list, ask: Callable, send: Callable, enabled: Callable[[], bool],
                 history: History, source: str):
        self.entries, self.ask, self.send = entries, ask, send
        self.enabled, self.history, self.source = enabled, history, source
        self.health = Health()
        self.watching = False
        self.missing: set = set()
        self.misses: dict = {}
        self._wake = asyncio.Event()

    def watch(self, on: bool) -> None:
        self.watching = bool(on)
        if on:
            self._wake.set()
            self._publish(with_history=True)

    async def run(self) -> None:
        if not self.entries:
            log.info("hv: no BECM values configured (becm.json)")
        n = 0
        last_history = 0.0
        while True:
            if self.entries and self.enabled():
                await self._round(n)
                n += 1
                snap = self.health.snapshot()
                now = time.time()
                added = now - last_history >= SLOW
                if added:
                    last_history = now
                    self.history.add(snap, now)
                if self.watching:
                    self._publish(with_history=added)   # a new trend point reaches an open page
            elif self.watching:
                self._publish()
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), FAST if self.watching else SLOW)
            except asyncio.TimeoutError:
                pass

    async def _round(self, n: int) -> None:
        got: dict = {}
        for e in self.entries:
            if n % e.every:
                continue
            reply = await self.ask(e.req, e.resp, request(e))
            vals = decode(e, reply)
            if vals is None:
                self.misses[e.name] = self.misses.get(e.name, 0) + 1
                if self.misses[e.name] >= 5:
                    self.missing.add(e.name)
                continue
            self.misses[e.name] = 0
            self.missing.discard(e.name)
            if e.count > 1 or e.name in ("block_v", "temp_f"):
                got.setdefault(e.name, []).extend(vals)
            else:
                got[e.name] = vals[0]
        if got:
            self.health.add(got)

    def _publish(self, with_history: bool = False) -> None:
        snap = self.health.snapshot()
        fields = {"configured": bool(self.entries), "source": self.source,
                  "missing": sorted(self.missing), "values": snap,
                  "car_on": bool(self.enabled())}
        if with_history or not hasattr(self, "_history_sent"):
            self._history_sent = True
            fields["history"] = self.history.recent()
        self.send(**fields)


class FakeBecm:
    """The sim's battery module: 25 blocks around 13.2 V that sag with current by their own
    resistance, a few temperature sensors, SOC drifting with current. `hv.json` in the run
    dir (the fakes' `hv` commands) sets current, a weak block and SOC."""

    BLOCKS = 25

    def __init__(self, path: str):
        self.path = path
        self.soc = 55.0

    def _cfg(self) -> dict:
        try:
            with open(self.path) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    async def ask(self, req: int, resp: int, payload: bytes) -> Optional[bytes]:
        await asyncio.sleep(0.01)
        did = payload[1] << 8 | payload[2]
        c = self._cfg()
        amps = float(c.get("current_a", 8 * math.sin(time.time() / 3)))
        weak, weak_mv = int(c.get("weak_block", -1)), float(c.get("weak_mv", 0))
        self.soc = float(c.get("soc_pct", self.soc))
        data = b""
        if did == 0x4801:                                   # block voltages, mV, 2 bytes each
            for b in range(self.BLOCKS):
                r = 0.018 + (0.012 if b == weak else 0) + 0.0004 * (b % 5)
                v = 13.2 + (self.soc - 55) * 0.01 - amps * r - (weak_mv / 1000 if b == weak else 0)
                data += int(v * 1000).to_bytes(2, "big")
        elif did == 0x4802:                                 # temperatures: 4 sensors, °C + 40
            data = bytes(int(27 + i * 1.5 + 40) for i in range(4))
        elif did == 0x4803:                                 # pack voltage 0.1 V, current 0.1 A signed
            v = 13.2 * self.BLOCKS - amps * 0.02 * self.BLOCKS
            data = int(v * 10).to_bytes(2, "big") + int(amps * 10).to_bytes(2, "big", signed=True)
        elif did == 0x4804:                                 # SOC 0.5 %
            data = bytes([int(self.soc * 2)])
        else:
            return bytes([0x7F, 0x22, 0x31])
        return bytes([0x62, did >> 8, did & 0xFF]) + data


# The sim's becm.json, matching FakeBecm (the real one comes from FORScan captures)
FAKE_ENTRIES = [
    Entry("block_v", 0x7E4, 0x7EC, 0x4801, 0, 2, 0.001, 0, False, 25, 2),
    Entry("temp_f", 0x7E4, 0x7EC, 0x4802, 0, 1, 1.8, -40 * 1.8 + 32, False, 4, 1, every=5),
    Entry("pack_v", 0x7E4, 0x7EC, 0x4803, 0, 2, 0.1),
    Entry("current_a", 0x7E4, 0x7EC, 0x4803, 2, 2, 0.1, 0, True),
    Entry("soc_pct", 0x7E4, 0x7EC, 0x4804, 0, 1, 0.5),
]
