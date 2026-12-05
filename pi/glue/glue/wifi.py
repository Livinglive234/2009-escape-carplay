"""Wi-Fi for the shell's Wi-Fi page (plan §3): saved networks that are in range, joined only when
the user taps one. EscaPi never lets NetworkManager join Wi-Fi on its own: every saved Wi-Fi
connection is kept at `connection.autoconnect no` (at start, on every refresh and every minute,
so a network added from the desktop is caught too). New networks are added from the desktop.

`Nmcli` runs NetworkManager's `nmcli`; `FakeNm` stands in for it in the sim, reading the
networks in range from a JSON file the fakes write. Both have the same async methods.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Optional

log = logging.getLogger(__name__)

ENFORCE_EVERY = 60.0        # s between autoconnect checks


def split_terse(line: str) -> list:
    """One line of `nmcli -t` output into fields (':' separates, '\\:' and '\\\\' are escaped)."""
    out, cur, esc = [], [], False
    for ch in line:
        if esc:
            cur.append(ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def parse_saved(text: str) -> list:
    """`nmcli -t -f NAME,UUID,TYPE,AUTOCONNECT,ACTIVE connection show` -> saved Wi-Fi connections."""
    saved = []
    for line in text.splitlines():
        f = split_terse(line)
        if len(f) >= 5 and f[2] in ("802-11-wireless", "wifi"):
            saved.append({"name": f[0], "uuid": f[1], "autoconnect": f[3] == "yes",
                          "active": f[4] == "yes"})
    return saved


def parse_scan(text: str) -> dict:
    """`nmcli -t -f SSID,SIGNAL,SECURITY device wifi list` -> {ssid: {signal, secure}}, the
    strongest entry for each SSID (several access points can share one)."""
    seen: dict = {}
    for line in text.splitlines():
        f = split_terse(line)
        if len(f) < 3 or not f[0]:
            continue
        try:
            signal = int(f[1])
        except ValueError:
            signal = 0
        if f[0] not in seen or signal > seen[f[0]]["signal"]:
            seen[f[0]] = {"signal": signal, "secure": f[2] not in ("", "--")}
    return seen


def in_range(saved: list, ssids: dict, scan: dict) -> list:
    """Saved connections whose SSID is in range (or that are connected), strongest first."""
    rows = []
    for c in saved:
        ssid = ssids.get(c["uuid"], c["name"])
        seen = scan.get(ssid)
        if seen is None and not c["active"]:
            continue
        rows.append({"name": c["name"], "uuid": c["uuid"], "ssid": ssid,
                     "signal": seen["signal"] if seen else 0,
                     "secure": seen["secure"] if seen else True, "active": c["active"]})
    rows.sort(key=lambda r: (not r["active"], -r["signal"], r["name"].lower()))
    return rows


class Nmcli:
    def __init__(self, nmcli: str = "nmcli", device: str = "wlan0"):
        self.nmcli, self.device = nmcli, device
        self._ssids: dict = {}          # uuid -> ssid, looked up once per connection

    async def _run(self, *args: str, timeout: float = 30.0) -> tuple[int, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                self.nmcli, *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        except FileNotFoundError:
            return 127, "nmcli is not installed"
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            return 124, "nmcli timed out"
        return proc.returncode, (out if proc.returncode == 0 else err).decode(errors="replace")

    async def saved(self) -> list:
        rc, text = await self._run("-t", "-f", "NAME,UUID,TYPE,AUTOCONNECT,ACTIVE", "connection", "show")
        if rc:
            raise OSError(text.strip())
        return parse_saved(text)

    async def ssid(self, uuid: str) -> Optional[str]:
        if uuid not in self._ssids:
            rc, text = await self._run("-g", "802-11-wireless.ssid", "connection", "show", uuid)
            if rc:
                return None
            self._ssids[uuid] = text.strip()
        return self._ssids[uuid]

    async def scan(self, rescan: bool) -> dict:
        rc, text = await self._run("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                                   "--rescan", "yes" if rescan else "no")
        if rc:
            raise OSError(text.strip())
        return parse_scan(text)

    async def no_autoconnect(self, uuid: str) -> None:
        rc, text = await self._run("connection", "modify", uuid, "connection.autoconnect", "no")
        if rc:
            log.error("can't turn off autoconnect for %s: %s", uuid, text.strip())

    async def up(self, uuid: str) -> tuple[bool, str]:
        rc, text = await self._run("connection", "up", "uuid", uuid, timeout=45.0)
        return rc == 0, text.strip()

    async def down(self, uuid: str) -> tuple[bool, str]:
        rc, text = await self._run("connection", "down", "uuid", uuid)
        return rc == 0, text.strip()

    async def forget(self, uuid: str) -> tuple[bool, str]:
        self._ssids.pop(uuid, None)
        rc, text = await self._run("connection", "delete", "uuid", uuid)
        return rc == 0, text.strip()

    async def ip(self) -> str:
        rc, text = await self._run("-g", "IP4.ADDRESS", "device", "show", self.device)
        return text.strip().split("\n")[0].split("/")[0] if rc == 0 else ""


class FakeNm:
    """The sim's NetworkManager: `wifi.json` in the run dir holds
    {"saved": [{"name", "uuid", "ssid", "autoconnect"}], "range": {ssid: signal}, "active": uuid}.
    The fakes edit it (`wifi ...` commands); a network added with autoconnect on shows that
    glue turns it off."""

    def __init__(self, path: str):
        self.path = path

    def _load(self) -> dict:
        try:
            with open(self.path) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"saved": [], "range": {}, "active": None}

    def _save(self, d: dict) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, self.path)

    async def saved(self) -> list:
        d = self._load()
        return [{"name": c["name"], "uuid": c["uuid"], "autoconnect": bool(c.get("autoconnect")),
                 "active": d.get("active") == c["uuid"]} for c in d.get("saved", [])]

    async def ssid(self, uuid: str) -> Optional[str]:
        return next((c.get("ssid", c["name"]) for c in self._load().get("saved", [])
                     if c["uuid"] == uuid), None)

    async def scan(self, rescan: bool) -> dict:
        if rescan:
            await asyncio.sleep(0.5)
        return {s: {"signal": int(v), "secure": True} for s, v in self._load().get("range", {}).items()}

    async def no_autoconnect(self, uuid: str) -> None:
        d = self._load()
        for c in d.get("saved", []):
            if c["uuid"] == uuid:
                c["autoconnect"] = False
        self._save(d)

    async def up(self, uuid: str) -> tuple[bool, str]:
        d = self._load()
        ssid = await self.ssid(uuid)
        if ssid not in d.get("range", {}):
            return False, "network not in range"
        await asyncio.sleep(1.0)
        d["active"] = uuid
        self._save(d)
        return True, ""

    async def down(self, uuid: str) -> tuple[bool, str]:
        d = self._load()
        if d.get("active") == uuid:
            d["active"] = None
            self._save(d)
        return True, ""

    async def forget(self, uuid: str) -> tuple[bool, str]:
        d = self._load()
        d["saved"] = [c for c in d.get("saved", []) if c["uuid"] != uuid]
        if d.get("active") == uuid:
            d["active"] = None
        self._save(d)
        return True, ""

    async def ip(self) -> str:
        return "192.168.1.50" if self._load().get("active") else ""


class Wifi:
    """Glue's side of the Wi-Fi page: actions from the shell, the list back to it."""

    def __init__(self, nm, send):
        self.nm, self.send = nm, send          # send(**fields) -> the shell's `wifi` message
        self.busy: Optional[str] = None         # uuid being joined / left
        self.error = ""
        self._lock = asyncio.Lock()

    async def run(self) -> None:
        while True:
            await self.refresh(rescan=False)
            await asyncio.sleep(ENFORCE_EVERY)

    async def enforce(self, saved: list) -> None:
        for c in saved:
            if c["autoconnect"]:
                log.info("wifi: autoconnect off for %s", c["name"])
                await self.nm.no_autoconnect(c["uuid"])
                c["autoconnect"] = False

    async def refresh(self, rescan: bool = True) -> None:
        async with self._lock:
            try:
                saved = await self.nm.saved()
                await self.enforce(saved)
                if rescan:
                    self.send(networks=None, scanning=True, busy=self.busy, error=self.error, ip="")
                scan = await self.nm.scan(rescan)
                ssids = {c["uuid"]: (await self.nm.ssid(c["uuid"])) or c["name"] for c in saved}
                rows = in_range(saved, ssids, scan)
                ip = await self.nm.ip() if any(r["active"] for r in rows) else ""
            except OSError as e:
                log.error("wifi: %s", e)
                self.send(networks=[], scanning=False, busy=None, error=str(e), ip="")
                return
            self.send(networks=rows, scanning=False, busy=self.busy, error=self.error, ip=ip)

    async def action(self, msg: dict) -> None:
        action, uuid = msg.get("action"), msg.get("uuid")
        if action == "scan":
            self.error = ""
            await self.refresh(rescan=True)
            return
        if not uuid or action not in ("connect", "disconnect", "forget"):
            log.warning("wifi: bad action %s", msg)
            return
        self.busy, self.error = uuid, ""
        await self.refresh(rescan=False)
        ok, why = await {"connect": self.nm.up, "disconnect": self.nm.down,
                         "forget": self.nm.forget}[action](uuid)
        log.info("wifi %s %s: %s", action, uuid, "ok" if ok else why)
        self.busy = None
        self.error = "" if ok else (why or f"couldn't {action}")
        await self.refresh(rescan=False)
