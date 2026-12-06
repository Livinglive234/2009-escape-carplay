"""Wireless radar and OUI alerts (plan §3): what the radar node hears, made into a list of nearby
devices for the radar page, and alerts for the ones on the watch list.

Receive only, from `firmware/radar-node` ({"t":"seen","kind":"ap|client|ble","mac","rssi","ch",
"name","mfg","n"} lines). Here:
- the maker, from the MAC's first three bytes (the OUI) in the IEEE list (`oui.tsv`: one
  "AABBCC<tab>Vendor" per line, made from IEEE's oui.csv by the image build); a MAC with the
  locally-administered bit set is randomized (private) and has no maker;
- the watch list (`watch.json`), rules that each give a label: {"label": "Axon", "vendor":
  "Axon"} (a substring of the maker's name), {"oui": "AA:BB:CC"}, {"ssid": regex},
  {"ble_name": regex}, {"mfg": 1234} (BLE company id), optionally {"kind": "ble"};
- each device's signal, smoothed, its trend (getting stronger or weaker) and when it was last
  heard; devices not heard for EXPIRE seconds are dropped. Nothing is written to disk unless
  the watched-sightings log is turned on, and then only watched ones.
- an alert for a watched device heard at MIN_RSSI or stronger, at most once per device per
  COOLDOWN.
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

EXPIRE = 180.0              # s without a sighting before a device leaves the list
COOLDOWN = 600.0            # s between alerts for the same device
MIN_RSSI = -80              # dBm: weaker watched devices show on the radar, no alert
TREND_WINDOW = 20.0         # s of signal history for the trend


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
                    if len(prefix) == 6 and name:
                        self.names[prefix.upper()] = name
        except FileNotFoundError:
            log.warning("radar: no OUI list at %s; makers won't be named", path)
        log.info("radar: %d OUIs", len(self.names))

    def vendor(self, mac: str) -> str:
        b = mac_bytes(mac)
        if not b or b[0] & 0x02:
            return ""
        return self.names.get(b[:3].hex().upper(), "")


@dataclass
class Rule:
    label: str
    vendor: str = ""
    oui: str = ""
    ssid: Optional[re.Pattern] = None
    ble_name: Optional[re.Pattern] = None
    mfg: Optional[int] = None
    kind: str = ""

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
                              kind=str(r.get("kind", ""))))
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
    label: str = ""                                  # watch-list label, "" if not watched
    alerted: float = -1e9

    def trend(self) -> float:
        """dB per 10 s over the last TREND_WINDOW (positive: getting stronger)."""
        h = self.history
        if len(h) < 3 or h[-1][0] - h[0][0] < 3:
            return 0.0
        n = len(h)
        mt, mr = sum(t for t, _ in h) / n, sum(r for _, r in h) / n
        stt = sum((t - mt) ** 2 for t, _ in h)
        return round(sum((t - mt) * (r - mr) for t, r in h) / stt * 10, 1) if stt else 0.0

    def view(self, now: float) -> dict:
        return {"kind": self.kind, "mac": self.mac, "vendor": self.vendor,
                "randomized": self.randomized, "name": self.name, "ch": self.ch,
                "mfg": self.mfg if self.mfg >= 0 else None, "rssi": round(self.rssi),
                "trend": self.trend(), "age": round(now - self.last, 1),
                "seen_for": round(now - self.first), "label": self.label,
                "history": [round(r) for _, r in self.history[-30:]]}


class Radar:
    def __init__(self, oui: OuiTable, rules: list, on_alert: Callable[[dict], None],
                 log_path: Optional[str] = None):
        self.oui, self.rules, self.on_alert = oui, rules, on_alert
        self.devices: dict = {}
        self.alerts_on = True
        self.min_rssi = MIN_RSSI
        self.log_path = log_path            # the watched-sightings log, None = off
        self.node_up = False
        self.stats: dict = {}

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
        d.history.append((now, float(rssi)))
        while d.history and now - d.history[0][0] > TREND_WINDOW:
            d.history.pop(0)
        if not d.label:
            d.label = next((r.label for r in self.rules if r.matches(d)), "")
        if d.label and d.rssi >= self.min_rssi and now - d.alerted >= COOLDOWN:
            d.alerted = now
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
        devs = sorted(self.devices.values(), key=lambda d: (not d.label, -d.rssi))
        return {"node": self.node_up, "alerts": self.alerts_on, "min_rssi": self.min_rssi,
                "watched": sum(1 for d in devs if d.label), "count": len(devs),
                "devices": [d.view(now) for d in devs[:150]], "stats": self.stats}

    def _log(self, d: Device, now: float) -> None:
        if not self.log_path:
            return
        try:
            os.makedirs(os.path.dirname(self.log_path) or ".", exist_ok=True)
            with open(self.log_path, "a") as f:
                f.write(json.dumps({"t": int(time.time()), "label": d.label, "kind": d.kind,
                                    "rssi": round(d.rssi)}) + "\n")
        except OSError as e:
            log.error("radar log: %s", e)
