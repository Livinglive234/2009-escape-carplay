"""Fake I/O node, FastCarPlay and key pipe, for running glue on a laptop.

    python3 -m glue.fakes /tmp/glue-sim      # terminal 1
    python3 -m glue.main --sim /tmp/glue-sim # terminal 2

Then type into terminal 1 (`help` lists the commands). What glue sends to each fake is printed.
The fake radio steps through its sources on each Media press, like the real one should.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

from .radar import FakeRadar

SOURCES = ["fm", "am", "cd", "siriusxm", "sync-usb", "aux"]

HELP = """\
I/O node:     vol <0-30> (radio knob)   door fl|fr|rl|rr|liftgate|glass|hood open|close
              speed <mph>   pedal <0-100>   tpms <fl> <fr> <rl> <rr>   gauge <name> <value>   rap end
              light park|low|high|fog|brake|reverse|dome on|off
              dtc <code> [stored|pending|permanent] [mil]   dtc none   turn left|right|hazard|off
              ign on|off   combo   hold   voice   source <name>   usb apple|stick   keyoff
FastCarPlay:  phone <name> [wired] [aa]   phone off (leaves range)   call|nav|siri|media start|stop
              song <title> [/ <artist>]   dongle off
Wi-Fi:        wifi saved <ssid> [auto]   wifi range <ssid> <signal>|off   wifi forget <ssid>
radar:        radar hunt on|off (the hunting antenna)   radar aim <degrees>   radar demo   radar add <axon|cradlepoint|flock|leonardo|ford|apple|...|random> <ap|client|ble> <rssi>   radar clear
parking aid:  park <ol> <il> <ir> <or> (inches, - for nothing)   park off
hybrid batt:  hv current <A>|auto   hv weak <block 0-24> <mV>   hv weak off   hv soc <pct>
desktop:      desktop logout   (the desktop session's Log out)
gateway:      gw select on|off   (direct source select, enables the nav setting)
other:        state   help   quit"""


class Fakes:
    def __init__(self, run_dir: str):
        self.dir = run_dir
        self.io_clients: list[asyncio.StreamWriter] = []
        self.fcp_clients: list[asyncio.StreamWriter] = []
        self.gw_clients: list[asyncio.StreamWriter] = []
        self.radar_clients: list[asyncio.StreamWriter] = []
        self.hunt_clients: list[asyncio.StreamWriter] = []
        self.hunt_server = None
        self.radar = FakeRadar()
        self.gw_select = False
        self.source = "fm"
        self.volume = 10                       # the radio's volume (0-30)
        self.doors: set = set()
        self.speed = 0.0                       # mph, re-sent every second like the OBD poller
        self.dtcs: list = []              # the fake car's trouble codes
        self.mil = False
        self.away: set = set()                 # paired phones out of range
        self.phone: dict | None = None
        self.paired = [{"address": "AA:BB:CC:DD:EE:01", "name": "iPhone"},
                       {"address": "AA:BB:CC:DD:EE:02", "name": "Pixel", "method": "AndroidAuto"}]
        self.mux = self.touch = self.usb = "?"
        self.hb = 0

    # --- servers ---

    async def serve(self) -> None:
        os.makedirs(self.dir, exist_ok=True)
        for name in ("io-node.sock", "fastcarplay.sock", "gateway.sock", "radar.sock", "radar-hunt.sock", "keys"):
            try:
                os.unlink(os.path.join(self.dir, name))
            except FileNotFoundError:
                pass
        io = await asyncio.start_unix_server(self._io_client, os.path.join(self.dir, "io-node.sock"))
        fcp = await asyncio.start_unix_server(self._fcp_client,
                                              os.path.join(self.dir, "fastcarplay.sock"))
        gw = await asyncio.start_unix_server(self._gateway_client,
                                             os.path.join(self.dir, "gateway.sock"))
        radar = await asyncio.start_unix_server(self._radar_client, os.path.join(self.dir, "radar.sock"))
        os.mkfifo(os.path.join(self.dir, "keys"))
        print(f"fakes listening in {self.dir}\n{HELP}")
        async with io, fcp, gw, radar:
            await asyncio.gather(self._keys(), self._stdin(), self._radar_lines(), self._speed())

    async def _speed(self) -> None:
        """The car's speed every second (glue treats a stale speed as moving)."""
        while True:
            await asyncio.sleep(1.0)
            self._send(self.io_clients, {"t": "car", "speed_mph": self.speed})

    async def _radar_client(self, r, w) -> None:
        self.radar_clients.append(w)
        self._send(self.radar_clients, {"t": "hello", "fw": "radar-node (sim)", "v": 1})
        try:
            while await r.readline():
                pass
        finally:
            self.radar_clients.remove(w)

    async def _radar_lines(self) -> None:
        n = 0
        while True:
            await asyncio.sleep(0.25 if self.radar.lock_ch else 0.5)
            n += 1
            if not self.radar.lock_ch or n % 2 == 0:
                for line in self.radar.lines():
                    self._send(self.radar_clients, line)
            for line in self.radar.lines(hunt=True):
                self._send(self.hunt_clients, line)

    async def _hunt_client(self, r, w) -> None:
        """The hunting node: plugged in with `radar hunt on`; takes lock / hop from glue."""
        self.hunt_clients.append(w)
        self._send(self.hunt_clients, {"t": "hello", "fw": "radar-node (sim)", "v": 2, "role": "hunt"})
        try:
            while line := await r.readline():
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("t") == "lock" and isinstance(msg.get("ch"), int):
                    self.radar.lock_ch = msg["ch"]
                    print(f"[hunt] locked on channel {msg['ch']}")
                elif msg.get("t") == "hop":
                    self.radar.lock_ch = 0
                    print("[hunt] hopping")
        finally:
            if w in self.hunt_clients:
                self.hunt_clients.remove(w)

    async def _hunt(self, on: bool) -> None:
        path = os.path.join(self.dir, "radar-hunt.sock")
        if on and self.hunt_server is None:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
            self.hunt_server = await asyncio.start_unix_server(self._hunt_client, path)
            print("hunting antenna plugged in")
        elif not on and self.hunt_server is not None:
            self.hunt_server.close()
            for w in list(self.hunt_clients):
                w.close()
            self.hunt_clients.clear()
            self.hunt_server = None
            self.radar.lock_ch = 0
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
            print("hunting antenna unplugged")

    async def _io_client(self, r, w) -> None:
        self.io_clients.append(w)
        self._send(self.io_clients, {"t": "hello", "v": 1})
        self._send(self.io_clients, {"t": "ign", "on": True})
        self._send(self.io_clients, {"t": "source", "source": self.source})
        self._send(self.io_clients, {"t": "volume", "level": self.volume})
        try:
            while line := await r.readline():
                self._from_glue_to_io(json.loads(line))
        finally:
            self.io_clients.remove(w)

    async def _fcp_client(self, r, w) -> None:
        self.fcp_clients.append(w)
        self._send([w], self._status())
        self._send([w], {"event": "paired", "phones": self.paired})
        try:
            while line := await r.readline():
                msg = json.loads(line)
                print(f"[fastcarplay] <- {msg}")
                self._send([w], {"ok": True, "cmd": msg.get("cmd")})
                self._fastcarplay_cmd(msg)
        finally:
            self.fcp_clients.remove(w)

    async def _gateway_client(self, r, w) -> None:
        # Stand-in for the CAN gateway: accepts glue's connection, prints what it sends, and
        # reports its status (`gw select on|off` toggles direct source select).
        self.gw_clients.append(w)
        self._send([w], self._gw_status())
        try:
            while line := await r.readline():
                print(f"[gateway] <- {line.decode().strip()}")
        finally:
            self.gw_clients.remove(w)

    def _gw_status(self) -> dict:
        return {"t": "status", "forwarding": True, "source-select": self.gw_select}

    async def _keys(self) -> None:
        path = os.path.join(self.dir, "keys")
        loop = asyncio.get_running_loop()
        while True:
            data = await loop.run_in_executor(None, _read_fifo, path)
            for b in data:
                print(f"[key pipe] <- {b}" + (" (siri)" if b == 115 else ""))

    # --- glue -> fakes ---

    def _from_glue_to_io(self, msg: dict) -> None:
        t = msg.get("t")
        if t == "hb":
            self.hb += 1
            return
        if t == "mux":
            self.mux = msg["to"]
        elif t == "touch":
            self.touch = msg["to"]
        elif t == "usb":
            self.usb = msg["mode"]
        elif t == "wheel" and msg.get("button") == "media":
            i = SOURCES.index(self.source) if self.source in SOURCES else 0
            self.source = SOURCES[(i + 1) % len(SOURCES)]
            print(f"[radio] Media press -> {self.source}")
            asyncio.get_running_loop().call_later(
                0.3, self._send, self.io_clients, {"t": "source", "source": self.source})
            return
        elif t == "wheel" and msg.get("button") in ("vol-up", "vol-down"):
            step = 1 if msg["button"] == "vol-up" else -1
            self.volume = max(0, min(30, self.volume + step))
            print(f"[radio] {msg['button']} press -> volume {self.volume}")
            asyncio.get_running_loop().call_later(
                0.05, self._send, self.io_clients, {"t": "volume", "level": self.volume})
            return
        if t == "dtc-read":
            print(f"[car] scan -> {[d['code'] for d in self.dtcs]}")
            asyncio.get_running_loop().call_later(
                1.2, self._send, self.io_clients, {"t": "car", "dtcs": self.dtcs, "mil": self.mil})
            return
        if t == "dtc-clear":
            # like the car: one code if given (permanent ones stay), else all; the light goes out
            code = msg.get("code")
            self.dtcs = [d for d in self.dtcs
                         if (code and d["code"] != code) or d["kind"] == "permanent"]
            if not any(d["kind"] != "pending" for d in self.dtcs):
                self.mil = False
            print(f"[car] clear {code or 'all codes'} -> {[d['code'] for d in self.dtcs]}")
            self._send(self.io_clients, {"t": "car", "dtcs": self.dtcs, "mil": self.mil})
            return
        print(f"[io-node] <- {msg}")

    def _fastcarplay_cmd(self, msg: dict) -> None:
        cmd, addr = msg.get("cmd"), msg.get("address")
        fcp = lambda **m: self._send(self.fcp_clients, m)
        if cmd == "inrange":
            fcp(event="inrange", addresses=[p["address"] for p in self.paired
                                            if p["address"] not in self.away])
        elif cmd == "list":
            fcp(event="paired", phones=self.paired)
        elif cmd == "connect":
            match = [p for p in self.paired if p["address"] == addr]
            if match:
                if self.phone:
                    fcp(event="phone", connected=False)      # the dongle drops the current one
                self.phone = {"name": match[0]["name"], "wifi": 1,
                              "method": match[0].get("method", "CarPlay")}
                fcp(**self._status())
        elif cmd == "disconnect":
            self.phone = None
            fcp(event="phone", connected=False)
        elif cmd == "forget":
            self.paired = [p for p in self.paired if p["address"] != addr]
            fcp(event="paired", phones=self.paired)

    # --- typed commands ---

    async def _stdin(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            line = await loop.run_in_executor(None, sys.stdin.readline)
            if not line:
                return
            try:
                self._command(line.split())
            except (IndexError, ValueError) as e:
                print(f"? {e}")

    def _command(self, w: list[str]) -> None:
        if not w:
            return
        io = lambda **m: self._send(self.io_clients, m)
        fcp = lambda **m: self._send(self.fcp_clients, m)
        match w:
            case ["help"]:
                print(HELP)
            case ["quit"]:
                os._exit(0)
            case ["state"]:
                print(f"mux={self.mux} touch={self.touch} usb={self.usb} source={self.source} "
                      f"phone={self.phone and self.phone['name']} heartbeats={self.hb}")
            case ["ign", on]:
                io(t="ign", on=on == "on")
            case ["combo"]:
                io(t="wheel", button="combo", ev="combo")
            case ["hold"]:
                io(t="wheel", button="voice", ev="hold")
            case ["voice"]:
                io(t="wheel", button="voice", ev="down")
            case ["door", name, ("open" | "close") as oc]:
                # car fakes, as decoded MS-CAN would give them
                self.doors = (self.doors | {name}) if oc == "open" else (self.doors - {name})
                io(t="car", doors=sorted(self.doors))
            case ["light", ("park" | "low" | "high" | "fog" | "brake" | "reverse" | "dome") as name, ("on" | "off") as oc]:
                io(t="car", lights={name: oc == "on"})
            case ["turn", ("left" | "right" | "hazard" | "off") as way]:
                io(t="car", lights={"turn_l": way in ("left", "hazard"), "turn_r": way in ("right", "hazard")})
            case ["pedal", pct]:
                io(t="car", gauges={"pedal_pct": float(pct)})
            case ["speed", mph]:
                self.speed = float(mph)
                io(t="car", speed_mph=self.speed)
            case ["tpms", *psi] if len(psi) == 4:
                io(t="car", tpms={w: {"psi": float(p)} for w, p in zip(("fl", "fr", "rl", "rr"), psi)})
            case ["dtc", "none"]:
                self.dtcs, self.mil = [], False
                io(t="car", dtcs=[], mil=False)
            case ["dtc", code, *rest]:
                # dtc P0420 [stored|pending|permanent] [mil]: add a trouble code
                kind = next((r for r in rest if r in ("stored", "pending", "permanent")), "stored")
                self.dtcs = [d for d in self.dtcs if d["code"] != code.upper()] + [{"code": code.upper(), "kind": kind}]
                self.mil = self.mil or "mil" in rest
                io(t="car", dtcs=self.dtcs, mil=self.mil)
            case ["gauge", name, value]:
                io(t="car", gauges={name: float(value)})
            case ["rap", "end"]:
                io(t="rap", on=False)
            case ["vol", level] if level.isdigit():
                # the driver turns the radio's knob
                self.volume = max(0, min(30, int(level)))
                io(t="volume", level=self.volume)
            case ["source", name]:
                self.source = name
                io(t="source", source=name)
            case ["usb", "apple"]:
                io(t="usb-detect", vid=0x05AC, pid=0x12A8)
            case ["usb", "stick"]:
                io(t="usb-detect", vid=0x0781, pid=0x5581, **{"class": "storage"})
            case ["keyoff"]:
                io(t="shutdown")
            case ["phone", "off"]:
                if self.phone:                      # the phone left: out of range until it's back
                    self.away |= {p["address"] for p in self.paired
                                  if p["name"] == self.phone["name"]}
                self.phone = None
                fcp(event="phone", connected=False)
            case ["phone", name, *rest] if set(rest) <= {"wired", "aa"}:
                self.away -= {p["address"] for p in self.paired if p["name"] == name}
                self.phone = {"name": name, "wifi": 0 if "wired" in rest else 1,
                              "method": "AndroidAuto" if "aa" in rest else "CarPlay"}
                fcp(**self._status())
            case ["gw", "select", ("on" | "off") as v]:
                self.gw_select = v == "on"
                self._send(self.gw_clients, self._gw_status())
            case ["dongle", "off"]:
                self.phone = None
                fcp(event="dongle", online=False)
            case ["song", *words] if words:
                # song <title> [/ <artist>]: the phone's now-playing info, as a media event
                title, _, artist = " ".join(words).partition(" / ")
                info = {"MediaSongName": title, "MediaSongDuration": 180000}
                if artist:
                    info["MediaArtistName"] = artist
                fcp(event="media", json=json.dumps(info))
            case ["media", ("start" | "stop") as s]:
                fcp(event="audio", kind="media", start=s == "start", code=10 + (s == "stop"))
            case [kind, ("start" | "stop") as s] if kind in ("call", "nav", "siri"):
                code = {"call": 4, "nav": 6, "siri": 8}[kind] + (s == "stop")
                fcp(event="audio", kind=kind, start=s == "start", code=code)
            case ["radar", "demo"]:
                self.radar.demo()
                print(f"radar: {len(self.radar.devices)} devices")
            case ["radar", "hunt", ("on" | "off") as oo]:
                asyncio.get_running_loop().create_task(self._hunt(oo == "on"))
            case ["radar", "aim", deg]:
                self.radar.aim = float(deg) % 360
                print(f"hunting antenna aimed at {self.radar.aim:.0f}°")
            case ["radar", "clear"]:
                self.radar.devices.clear()
            case ["radar", "add", key, kind, rssi]:
                self.radar.add(key, kind, float(rssi))
            case ["park", "off"]:
                io(t="car", park=[None] * 4)
            case ["park", *dist] if len(dist) == 4:
                io(t="car", park=[None if d == "-" else float(d) for d in dist])
            case ["hv", *rest]:
                self._hv(rest)
            case ["wifi", *rest]:
                self._wifi(rest)
            case ["desktop", "logout"]:
                path = os.path.join(self.dir, "desktop.in")
                try:
                    fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
                    os.write(fd, b"logout\n")
                    os.close(fd)
                except OSError:
                    print("? no desktop running")
            case _:
                print("? unknown; type help")

    def _hv(self, w: list) -> None:
        """The sim's hybrid battery module (glue's FakeBecm reads hv.json)."""
        path = os.path.join(self.dir, "hv.json")
        try:
            with open(path) as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        match w:
            case ["current", "auto"]:
                d.pop("current_a", None)
            case ["current", amps]:
                d["current_a"] = float(amps)
            case ["weak", "off"]:
                d.pop("weak_block", None); d.pop("weak_mv", None)
            case ["weak", block, mv]:
                d["weak_block"], d["weak_mv"] = int(block), float(mv)
            case ["soc", pct]:
                d["soc_pct"] = float(pct)
            case _:
                print("? hv current <A>|auto | hv weak <block> <mV> | hv weak off | hv soc <pct>")
                return
        with open(path, "w") as f:
            json.dump(d, f)
        print(f"hv: {d}")

    def _wifi(self, w: list) -> None:
        """The sim's NetworkManager (glue reads wifi.json, see glue/wifi.py FakeNm)."""
        path = os.path.join(self.dir, "wifi.json")
        try:
            with open(path) as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {"saved": [], "range": {}, "active": None}
        match w:
            case ["saved", ssid, *auto]:
                if not any(c["ssid"] == ssid for c in d["saved"]):
                    d["saved"].append({"name": ssid, "ssid": ssid, "uuid": "uuid-" + ssid,
                                       "autoconnect": auto == ["auto"]})
            case ["range", ssid, "off"]:
                d["range"].pop(ssid, None)
                if d.get("active") == "uuid-" + ssid:
                    d["active"] = None
            case ["range", ssid, signal]:
                d["range"][ssid] = int(signal)
            case ["forget", ssid]:
                d["saved"] = [c for c in d["saved"] if c["ssid"] != ssid]
            case _:
                print("? wifi saved <ssid> [auto] | wifi range <ssid> <signal>|off | wifi forget <ssid>")
                return
        with open(path, "w") as f:
            json.dump(d, f, indent=1)
        print(f"wifi: {len(d['saved'])} saved, in range {d['range']}")

    def _status(self) -> dict:
        if not self.phone:
            return {"event": "status", "dongle": True, "phone": False}
        return {"event": "status", "dongle": True, "phone": True, "name": self.phone["name"],
                "method": self.phone["method"], "wifi": self.phone["wifi"]}

    @staticmethod
    def _send(clients, msg: dict) -> None:
        for w in clients:
            w.write((json.dumps(msg) + "\n").encode())


def _read_fifo(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def main() -> None:
    run_dir = sys.argv[1] if len(sys.argv) > 1 else "/tmp/glue-sim"
    try:
        asyncio.run(Fakes(run_dir).serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
