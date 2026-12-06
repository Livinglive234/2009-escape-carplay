"""The sim's radar node: made-up devices around the car, sent like the real node's lines.

Used by the fakes (glue.fakes): `radar demo` puts a crowd of ordinary devices and a few watched
ones around, their signals drifting; `radar add <vendor-key> <kind> <rssi>` adds one;
`radar clear` empties it. Vendor keys pick a prefix from oui-sample.tsv (invented prefixes,
for the sim only).
"""

from __future__ import annotations

import math
import random
import time

SAMPLE = {   # key -> prefix in oui-sample.tsv (invented; not real IEEE assignments)
    "axon": "00A1A1", "cradlepoint": "00A2A2", "flock": "00A3A3", "motorola": "00A4A4",
    "apple": "00B1B1", "samsung": "00B2B2", "tplink": "00B3B3", "netgear": "00B4B4",
    "google": "00B5B5", "ford": "00B6B6", "leonardo": "00A5A5A0",
}
ORDINARY = ["apple", "samsung", "tplink", "netgear", "google", "ford"]
SSIDS = ["HOME-5G", "NETGEAR42", "xfinitywifi", "TP-Link_2.4G", "Pixel_7", "SYNC 1234", ""]


class FakeRadar:
    def __init__(self):
        self.devices: list = []

    def add(self, key: str, kind: str, rssi: float, name: str = "") -> None:
        if key == "random":
            mac = [random.randrange(256) for _ in range(6)]
            mac[0] = (mac[0] | 0x02) & 0xFE                 # locally administered: private
        else:
            p = bytes.fromhex(SAMPLE[key])               # 3 or 4 bytes (MA-M: 7 hex + a nibble)
            mac = list(p) + [random.randrange(256) for _ in range(6 - len(p))]
        self.devices.append({"kind": kind, "mac": ":".join(f"{b:02x}" for b in mac),
                             "base": rssi, "phase": random.random() * 6.28,
                             "period": random.uniform(20, 90), "name": name,
                             "ch": random.choice([1, 6, 11]) if kind != "ble" else 0})

    def demo(self) -> None:
        self.devices.clear()
        for _ in range(14):
            kind = random.choice(["ap", "ap", "client", "ble", "ble"])
            key = random.choice(ORDINARY)
            self.add(key, kind, random.uniform(-92, -55), random.choice(SSIDS) if kind == "ap" else "")
        for _ in range(8):
            self.add("random", random.choice(["client", "ble"]), random.uniform(-95, -60))
        self.add("cradlepoint", "ap", -72, "IBR900-1a2")
        self.add("axon", "ble", -84)
        self.add("flock", "ap", -88, "")
        self.add("leonardo", "client", -78)
        self.add("ford", "ap", -70, "SYNC 5A1C")
        self.add("apple", "ap", -66, "FordPass Wi-Fi")

    def lines(self) -> list:
        t = time.time()
        out = []
        for d in self.devices:
            if random.random() < 0.15:                      # not every device every half second
                continue
            rssi = d["base"] + 10 * math.sin(t * 6.28 / d["period"] + d["phase"]) + random.uniform(-3, 3)
            out.append({"t": "seen", "kind": d["kind"], "mac": d["mac"], "rssi": round(rssi),
                        "ch": d["ch"], "name": d["name"], "mfg": -1, "n": random.randint(1, 4)})
        return out
