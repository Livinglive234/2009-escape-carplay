"""Wireless radar and OUI alerts (plan §3): what the radar node hears, made into a list of nearby
devices for the radar page, and alerts for the ones on the watch list.

Receive only, from `firmware/radar-node` ({"t":"seen","kind":"ap|client|ble","mac","rssi","ch",
"name","mfg","n"} lines). Here:
- the maker, from the MAC's first bytes in the IEEE lists (`oui.tsv`: one "PREFIX<tab>Vendor"
  per line, PREFIX 6, 7 or 9 hex digits for the MA-L, MA-M and MA-S registries, made by the
  image build); the longest match wins; a MAC with the locally-administered bit set is
  randomized (private) and has no maker;
- the watch list (`watch.json`), rules that each give a label: {"label": "Axon", "vendor":
  "Axon"} (a substring of the maker's name), {"oui": "AA:BB:CC"}, {"ssid": regex},
  {"ble_name": regex}, {"mfg": 1234} (BLE company id), optionally {"kind": "ble"};
  "category": "watch" (the default: flagged, alerts) or "car" (car makers' hotspots and
  modules: shown only with the show-cars setting, never alerts); "log": true writes each
  sighting (cooldown as for alerts) to the radar log on /data, even with alerts off;
- each device's signal, smoothed, its trend (getting stronger or weaker) and when it was last
  heard; devices not heard for EXPIRE seconds are dropped. Nothing is written to disk unless
  the watched-sightings log is turned on, and then only watched ones.
- an alert for a watched device heard at MIN_RSSI or stronger, at most once per device per
  COOLDOWN.

Hunting: a second node with a directional antenna (role "hunt", see the firmware) can be plugged
in. Then each device's signal on it is compared with the main node's: a directional antenna
hears what's in its beam about GAIN dB louder than the omni does, and what's behind it quieter,
so the difference places the device relative to where the antenna points (0° = straight ahead
of the antenna, 180° = behind it; left or right can't be told, so each device keeps a side).
Locking onto a device keeps the hunting node on that device's channel, for fast updates.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

log = logging.getLogger(__name__)

LOG_MAX_BYTES = 1_000_000      # the radar log on /data: this much, plus one older file

EXPIRE = 180.0              # s without a sighting before a device leaves the list
COOLDOWN = 600.0            # s between alerts for the same device
MIN_RSSI = -80              # dBm: weaker watched devices show on the radar, no alert
TREND_WINDOW = 20.0         # s of signal history for the trend
GAIN = 10.0                 # dB: the directional antenna over the omni, in its beam (calibrate)
DIR_FRESH = 5.0             # s: the directional reading must be this recent (it's what moves)
MAIN_FRESH = 30.0           # s: the omni reading is only a baseline, so it may be older (the
                            # main node misses devices now and then, and while the hunting node
                            # is locked onto one channel it keeps hearing the device anyway)
NEAR_RSSI = -55             # dBm: "ignore all near" takes everything at least this strong


def mac_bytes(mac: str) -> Optional[bytes]:
    try:
        b = bytes.fromhex(mac.replace(":", "").replace("-", ""))
    except ValueError:
        return None
    return b if len(b) == 6 else None


def randomized(mac: str) -> bool:
    b = mac_bytes(mac)
    return bool(b and b[0] & 0x02)


class OuiTable:
    def __init__(self, path: Optional[str]):
        self.names: dict = {}
        if not path:
            return
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    prefix, _, name = line.rstrip("\n").partition("\t")
                    if len(prefix) in (6, 7, 9) and name:
                        self.names[prefix.upper()] = name
        except FileNotFoundError:
            log.warning("radar: no OUI list at %s; makers won't be named", path)
        log.info("radar: %d OUIs", len(self.names))

    def vendor(self, mac: str) -> str:
        b = mac_bytes(mac)
        if not b or b[0] & 0x02:
            return ""
        h = b.hex().upper()
        return self.names.get(h[:9]) or self.names.get(h[:7]) or self.names.get(h[:6], "")


@dataclass
class Rule:
    label: str
    vendor: str = ""
    oui: str = ""
    ssid: Optional[re.Pattern] = None
    ble_name: Optional[re.Pattern] = None
    mfg: Optional[int] = None
    kind: str = ""
    category: str = "watch"           # watch | car
    log: bool = False

    def matches(self, d: "Device") -> bool:
        if self.kind and self.kind != d.kind:
            return False
        if self.vendor and self.vendor.lower() in d.vendor.lower():
            return True
        if self.oui and d.mac.upper().startswith(self.oui.upper()):
            return True
        if self.ssid and d.kind in ("ap", "client") and d.name and self.ssid.search(d.name):
            return True
        if self.ble_name and d.kind == "ble" and d.name and self.ble_name.search(d.name):
            return True
        if self.mfg is not None and d.kind == "ble" and d.mfg == self.mfg:
            return True
        return False


def load_rules(path: Optional[str]) -> list:
    """watch.json -> rules; bad entries are skipped (logged)."""
    raw: dict = {}
    if path:
        try:
            with open(path) as f:
                raw = json.load(f)
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            log.error("radar: %s unreadable: %s", path, e)
    rules = []
    for r in raw.get("rules", []):
        try:
            rules.append(Rule(label=str(r["label"]), vendor=str(r.get("vendor", "")),
                              oui=str(r.get("oui", "")),
                              ssid=re.compile(r["ssid"], re.I) if r.get("ssid") else None,
                              ble_name=re.compile(r["ble_name"], re.I) if r.get("ble_name") else None,
                              mfg=int(r["mfg"]) if r.get("mfg") is not None else None,
                              kind=str(r.get("kind", "")),
                              category="car" if r.get("category") == "car" else "watch",
                              log=bool(r.get("log", False))))
        except (KeyError, ValueError, TypeError, re.error) as e:
            log.error("radar: bad watch rule %s: %s", r, e)
    return rules


@dataclass
class Device:
    kind: str
    mac: str
    vendor: str = ""
    randomized: bool = False
    name: str = ""
    ch: int = 0
    mfg: int = -1
    rssi: float = -100.0
    history: list = field(default_factory=list)      # (time, rssi)
    first: float = 0.0
    last: float = 0.0
    label: str = ""                                  # watch-list label, "" if not matched
    category: str = ""                               # watch | car | ""
    log: bool = False
    alerted: float = -1e9
    dir_rssi: Optional[float] = None                 # from the hunting node
    dir_last: float = -1e9
    main_last: float = -1e9

    def trend(self) -> float:
        """dB per 10 s over the last TREND_WINDOW (positive: getting stronger)."""
        h = self.history
        if len(h) < 3 or h[-1][0] - h[0][0] < 3:
            return 0.0
        n = len(h)
        mt, mr = sum(t for t, _ in h) / n, sum(r for _, r in h) / n
        stt = sum((t - mt) ** 2 for t, _ in h)
        return round(sum((t - mt) * (r - mr) for t, r in h) / stt * 10, 1) if stt else 0.0

    def angle(self, now: float, gain: float) -> Optional[float]:
        """Where it is relative to the hunting antenna, 0 (in the beam) to 180 (behind), from
        how much louder the directional antenna hears it than the omni; None without both."""
        if self.dir_rssi is None or now - self.dir_last > DIR_FRESH or now - self.main_last > MAIN_FRESH:
            return None
        diff = self.dir_rssi - self.rssi
        # diff >= gain - 2: in the beam; diff <= -6: behind; in between, along the sides
        f = (diff + 6) / (gain + 4)
        return round(180 * (1 - max(0.0, min(1.0, f))))

    def view(self, now: float) -> dict:
        return {"kind": self.kind, "mac": self.mac, "vendor": self.vendor,
                "randomized": self.randomized, "name": self.name, "ch": self.ch,
                "mfg": self.mfg if self.mfg >= 0 else None, "rssi": round(self.rssi),
                "trend": self.trend(), "age": round(now - self.last, 1),
                "seen_for": round(now - self.first), "label": self.label,
                "category": self.category,
                "history": [round(r) for _, r in self.history[-30:]],
                "dir_rssi": None if self.dir_rssi is None or now - self.dir_last > DIR_FRESH
                else round(self.dir_rssi)}


class Radar:
    def __init__(self, oui: OuiTable, rules: list, on_alert: Callable[[dict], None],
                 log_path: Optional[str] = None):
        self.oui, self.rules, self.on_alert = oui, rules, on_alert
        self.devices: dict = {}
        self.alerts_on = True
        self.min_rssi = MIN_RSSI
        self.log_path = log_path            # the radar log (rules with "log": true), None = off
        self.show_cars = False              # car makers' hotspots on the radar page
        self.node_up = False
        self.hunt_up = False
        self.gain = GAIN
        self.lock: Optional[tuple] = None           # (kind, mac) being hunted
        self.stats: dict = {}
        self.ignored: dict = {}                     # mac -> {"mac", "name", "text"}: left off the list
        self.on_ignored_change: Optional[Callable[[], None]] = None   # to save the list

    # --- ignored devices: the phones, dongle and SYNC in your own car ---
    # An entry matches the device's address, or its name when it has one (private addresses
    # rotate, names don't). Watched devices are never ignored.

    def is_ignored(self, d: Device) -> bool:
        if d.category == "watch" or (d.kind, d.mac) == self.lock:
            return False
        if d.mac in self.ignored:
            return True
        return bool(d.name) and any(e["name"] == d.name for e in self.ignored.values())

    def _ignored_changed(self) -> None:
        if self.on_ignored_change:
            self.on_ignored_change()

    def ignore(self, kind: str, mac: str) -> bool:
        d = self.devices.get((kind, str(mac).lower()))
        if d is None or d.category == "watch":
            return False
        self.ignored[d.mac] = {"mac": d.mac, "name": d.name,
                               "text": d.vendor or d.name or ("Private address" if d.randomized else d.mac)}
        self._ignored_changed()
        return True

    def ignore_near(self, threshold: float = NEAR_RSSI) -> int:
        """Ignore everything heard at threshold dBm or stronger right now (what's in the car)."""
        n = 0
        for d in list(self.devices.values()):
            if d.rssi >= threshold and d.category != "watch" and d.mac not in self.ignored:
                n += self.ignore(d.kind, d.mac)
        return n

    def unignore(self, mac: str) -> bool:
        if self.ignored.pop(str(mac).lower(), None) is None:
            return False
        self._ignored_changed()
        return True

    def clear_ignored(self) -> None:
        if self.ignored:
            self.ignored.clear()
            self._ignored_changed()

    def load_ignored(self, entries) -> None:
        self.ignored = {}
        for e in entries if isinstance(entries, list) else []:
            if isinstance(e, dict) and mac_bytes(str(e.get("mac", ""))):
                mac = str(e["mac"]).lower()
                self.ignored[mac] = {"mac": mac, "name": str(e.get("name", ""))[:32],
                                     "text": str(e.get("text", mac))[:40]}

    def seen_dir(self, msg: dict, now: float) -> Optional[Device]:
        """A sighting from the hunting node: only its directional signal is kept (a device the
        main node hasn't heard yet is added, so pointing at something finds it too)."""
        kind, mac = msg.get("kind"), str(msg.get("mac", "")).lower()
        rssi = msg.get("rssi")
        if kind not in ("ap", "client", "ble") or not mac_bytes(mac) or not isinstance(rssi, (int, float)):
            return None
        d = self.devices.get((kind, mac))
        if d is None:
            d = self.seen(msg, now)
            d.main_last = -1e9                      # not really heard by the main node
        d.dir_rssi = rssi if d.dir_rssi is None or now - d.dir_last > 10 else d.dir_rssi * 0.5 + rssi * 0.5
        d.dir_last = now
        return d

    def seen(self, msg: dict, now: float) -> Optional[Device]:
        kind, mac = msg.get("kind"), str(msg.get("mac", "")).lower()
        rssi = msg.get("rssi")
        if kind not in ("ap", "client", "ble") or not mac_bytes(mac) or not isinstance(rssi, (int, float)):
            return None
        key = (kind, mac)
        d = self.devices.get(key)
        if d is None:
            d = Device(kind, mac, vendor=self.oui.vendor(mac), randomized=randomized(mac),
                       first=now, rssi=float(rssi))
            self.devices[key] = d
        if msg.get("name"):
            d.name = str(msg["name"])[:32]
        if isinstance(msg.get("ch"), int) and msg["ch"]:
            d.ch = msg["ch"]
        if isinstance(msg.get("mfg"), int) and msg["mfg"] >= 0:
            d.mfg = msg["mfg"]
        d.rssi = rssi if now - d.last > 10 else d.rssi * 0.6 + rssi * 0.4
        d.last = now
        d.main_last = now
        d.history.append((now, float(rssi)))
        while d.history and now - d.history[0][0] > TREND_WINDOW:
            d.history.pop(0)
        if not d.label:
            rule = next((r for r in self.rules if r.matches(d)), None)
            if rule:
                d.label, d.category, d.log = rule.label, rule.category, rule.log
        if d.category == "watch" and d.rssi >= self.min_rssi and now - d.alerted >= COOLDOWN:
            d.alerted = now
            if d.log:
                self._log(d, now)
            log.info("radar: watched %s (%s %s) at %d dBm%s", d.label, d.kind, d.mac, round(d.rssi),
                     "" if self.alerts_on else ", alerts off")
            if self.alerts_on:
                self.on_alert({"label": d.label, "kind": d.kind, "mac": d.mac,
                               "vendor": d.vendor, "name": d.name, "rssi": round(d.rssi)})
        return d

    def expire(self, now: float) -> None:
        for key in [k for k, d in self.devices.items() if now - d.last > EXPIRE]:
            del self.devices[key]

    def snapshot(self, now: float) -> dict:
        devs = sorted((d for d in self.devices.values()
                       if (self.show_cars or d.category != "car") and not self.is_ignored(d)),
                      key=lambda d: ((d.kind, d.mac) != self.lock, d.category != "watch", -d.rssi))
        return {"node": self.node_up, "alerts": self.alerts_on, "min_rssi": self.min_rssi,
                "show_cars": self.show_cars,
                "ignored": list(self.ignored.values()), "near_dbm": NEAR_RSSI,
                "watched": sum(1 for d in devs if d.category == "watch"),
                "cars": sum(1 for d in devs if d.category == "car"), "count": len(devs),
                "devices": [dict(d.view(now), angle=d.angle(now, self.gain) if self.hunt_up else None)
                            for d in devs[:150]],
                "hunt": {"up": self.hunt_up, "gain": self.gain,
                         "lock": {"kind": self.lock[0], "mac": self.lock[1]} if self.lock else None},
                "stats": self.stats}

    def _log(self, d: Device, now: float) -> None:
        if not self.log_path:
            return
        try:
            os.makedirs(os.path.dirname(self.log_path) or ".", exist_ok=True)
            # Capped: past LOG_MAX_BYTES the log becomes <log>.1 (replacing the older one).
            if os.path.exists(self.log_path) and os.path.getsize(self.log_path) >= LOG_MAX_BYTES:
                os.replace(self.log_path, self.log_path + ".1")
            with open(self.log_path, "a") as f:
                f.write(json.dumps({"t": int(time.time()), "label": d.label, "kind": d.kind,
                                    "mac": d.mac, "vendor": d.vendor, "name": d.name,
                                    "rssi": round(d.rssi)}) + "\n")
        except OSError as e:
            log.error("radar log: %s", e)
