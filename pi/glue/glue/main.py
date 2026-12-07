"""The glue service: wires the state machine to the real (or fake) devices.

    python3 -m glue.main --config /etc/glue.json
    python3 -m glue.main --sim /tmp/glue-sim     # against the fakes in glue.fakes
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import subprocess
import sys
from dataclasses import asdict

from . import state
from .links.compositor import Compositor
from .links.fastcarplay import FastCarPlay
from .links.gateway import Gateway
from .links.ionode import IoNode
from .links.ipod import Ipod
from .links.shell import Shell
from .phones import PhonePolicy, PhoneStore
from .store import load_json, save_json
from .volume import Volume
from .wifi import FakeNm, Nmcli, Wifi
from .radar import OuiTable, Radar, load_rules
from .links.jsonlines import JsonLink
from .hvbattery import FAKE_ENTRIES, FakeBecm, History, HvBattery, load_entries
from .desktop import DesktopSession, Passcode, valid_code
from . import candecode
from .obd import ObdCan, ObdPoller
from .vehicle import Vehicle
from .sources import SourceSelector

log = logging.getLogger("glue")

DEFAULTS = {
    "io_node": "/dev/io-node",
    "gateway": "/dev/can-gw",
    "fastcarplay_socket": "/run/fastcarplay/control.sock",
    "key_pipe": "/run/fastcarplay/keys",
    "shell_socket": "/run/glue/shell.sock",
    "ipod_socket": "/run/glue/ipod.sock",
    "require_shell": True,                # Pi ready = FastCarPlay up and the shell rendered
    "phone_store": "/data/glue/phones.json",
    "settings_store": "/data/glue/settings.json",
    "volume_store": "/data/glue/volume.json",
    "obd_can": None,                      # e.g. "can0": USB-CAN at the back of the OBD port
    "obd_port": None,                     # or an OBDLink serial port (bench); None = off
    "volume_max": 30,                     # the radio's top volume step (check on the car)
    "volume_top_fallback": False,         # show volume changes on the top display instead
    "version": "dev",                     # set by the image build
    "poweroff_command": ["systemctl", "poweroff"],
    "focus_command": ["wlrctl", "toplevel", "focus"],
    "wifi_device": "wlan0",
    "park_overlay": "/data/glue/park-overlay.json",   # parking boxes lined up on the camera
    # radar nodes: paths or globs; each says its role (main / hunt) in its hello
    "radar_nodes": ["/dev/radar-node-*"],
    "radar_oui": "/opt/escapi/oui.tsv",
    "radar_watch": "/data/glue/watch.json",
    "radar_log": "/data/glue/radar-log.jsonl",   # sightings of rules with "log": true only
    "radar_ignore": "/data/glue/radar-ignore.json",   # devices the radar leaves off its list
    "becm_config": "/data/glue/becm.json",   # the BECM's values (from FORScan captures)
    "hv_history": "/data/glue/hv-history.jsonl",
    "hv_fake": None,                      # sim: hv.json for the fake battery module
    "wifi_fake": None,                    # sim: a JSON file standing in for NetworkManager
    "desktop_store": "/data/glue/desktop.json",
    # the desktop session: a nested labwc with its own config (pi/system/desktop)
    # HOME on /data: the root is read-only (overlay), and the desktop's files, SSH keys, Tabby's
    # vault and the Firefox profile must survive a reboot
    # Its own D-Bus session too, so KWallet and anything else it starts end with it (a wallet
    # never stays open after logging out or driving off)
    "desktop_command": ["env", "HOME=/data/desktop", "dbus-run-session", "--",
                        "labwc", "-C", "/etc/escapi/desktop"],
    "tick": 0.1,
}


def sim_config(run_dir: str) -> dict:
    return {**DEFAULTS,
            "io_node": os.path.join(run_dir, "io-node.sock"),
            "gateway": os.path.join(run_dir, "gateway.sock"),
            "fastcarplay_socket": os.path.join(run_dir, "fastcarplay.sock"),
            "key_pipe": os.path.join(run_dir, "keys"),
            "shell_socket": os.path.join(run_dir, "shell.sock"),
            "ipod_socket": os.path.join(run_dir, "ipod.sock"),
            "phone_store": os.path.join(run_dir, "phones.json"),
            "settings_store": os.path.join(run_dir, "settings.json"),
            "volume_store": os.path.join(run_dir, "volume.json"),
            "focus_command": None,
            "wifi_fake": os.path.join(run_dir, "wifi.json"),
            "hv_fake": os.path.join(run_dir, "hv.json"),
            "radar_nodes": [os.path.join(run_dir, "radar.sock"), os.path.join(run_dir, "radar-hunt.sock")],
            "radar_log": os.path.join(run_dir, "radar-log.jsonl"),
            "radar_ignore": os.path.join(run_dir, "radar-ignore.json"),
            "radar_oui": os.path.join(os.path.dirname(__file__), "fakes", "oui-sample.tsv"),
            "radar_watch": os.path.join(os.path.dirname(__file__), "..", "..", "system", "radar", "watch.json"),
            "park_overlay": os.path.join(run_dir, "park-overlay.json"),
            "hv_history": os.path.join(run_dir, "hv-history.jsonl"),
            "desktop_store": os.path.join(run_dir, "desktop.json"),
            "desktop_command": [sys.executable, "-m", "glue.fakes.desktop", run_dir],
            "poweroff_command": None}


class Glue:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.loop = asyncio.get_running_loop()
        self.brain = state.Brain()
        self.queue: asyncio.Queue = asyncio.Queue()
        self.io = IoNode(cfg["io_node"], self.emit, self.now)
        self.gw = Gateway(cfg["gateway"])
        self.wm = Compositor(cfg["focus_command"])
        self.fcp = FastCarPlay(cfg["fastcarplay_socket"], cfg["key_pipe"], self.emit,
                               on_up=self._fastcarplay_up, on_raw=self._fastcarplay_msg)
        self.shell = Shell(cfg["shell_socket"], self.emit, self.now,
                           on_ready=self._check_ready, on_phone_action=self._phone_action,
                           on_music=self._pi_music)
        # SYNC's play/pause/next/prev go to the phone; the phone's track goes back to SYNC.
        self.ipod = Ipod(cfg["ipod_socket"], on_key=self._sync_key)
        self._pi_playing = False
        self._phone_playing = False
        self.store = PhoneStore(cfg["phone_store"])
        self.phones = PhonePolicy(phones=self.store.load())
        self.sources = SourceSelector(press_media=lambda: self.io.press("media"),
                                      direct=self.gw.select_source,
                                      on_fail=lambda s: self.emit(state.SourceFailed(s)))
        self._pi_ready_sent = False
        saved = load_json(cfg["settings_store"], {})
        for name in state.USER_SETTINGS:
            if isinstance(saved.get(name), bool):
                setattr(self.brain.settings, name, saved[name])
        self.shell.on_setting = self._setting
        self.shell.on_dtc = self._dtc
        self._saved_ignored = saved.get("dtc_ignored")
        self.shell.on_volume = self._shell_volume
        nm = FakeNm(cfg["wifi_fake"]) if cfg["wifi_fake"] else Nmcli(device=cfg["wifi_device"])
        self.wifi = Wifi(nm, lambda **f: self.shell.send("wifi", **f))
        self.shell.on_wifi = lambda msg: self.loop.create_task(self.wifi.action(msg))
        self.passcode = Passcode(cfg["desktop_store"])
        self.desktop = DesktopSession(cfg["desktop_command"], self._desktop_ended)
        self.shell.on_desktop = self._desktop_msg
        self._desktop_status()
        self.volume = Volume(max_level=cfg["volume_max"])
        self.volume.load(load_json(cfg["volume_store"], {}))
        self.io.listeners.append(self._io_msg)
        self.vehicle = Vehicle()
        if isinstance(self._saved_ignored, list):
            self.vehicle.update({"dtc_ignored": self._saved_ignored})
        self._last_car = None
        car_on = lambda: self.brain.power == state.ON
        self.obd = ObdPoller(cfg["obd_port"], self._obd_values, enabled=car_on,
                             on_codes=self._codes, on_result=self._dtc_result)
        self.obd_can = ObdCan(cfg["obd_can"], self._obd_values, enabled=car_on,
                              on_codes=self._codes, on_result=self._dtc_result)
        self._scanning = False
        # the hybrid battery page (plan §14): the BECM through the OBD-port adapter, or a fake
        if cfg["hv_fake"]:
            fake = FakeBecm(cfg["hv_fake"])
            entries, ask, source = FAKE_ENTRIES, fake.ask, "sim"
        else:
            entries, ask, source = load_entries(cfg["becm_config"]), self.obd_can.ask, "becm"
        self.hv = HvBattery(entries, ask, lambda **f: self.shell.send("hv", **f), car_on,
                            History(cfg["hv_history"]), source)
        self.shell.on_park_cal = self._park_cal
        self.shell.send("park-cal", values=load_json(cfg["park_overlay"], {}))
        # wireless radar (plan §3): the radar node's sightings, the radar page, alerts
        if not os.path.exists(cfg["radar_watch"]) and os.path.exists("/etc/escapi/radar/watch.json"):
            try:                          # the shipped watch list, editable on /data from then on
                os.makedirs(os.path.dirname(cfg["radar_watch"]), exist_ok=True)
                with open("/etc/escapi/radar/watch.json") as src, open(cfg["radar_watch"], "w") as dst:
                    dst.write(src.read())
            except OSError as e:
                log.error("radar: can't copy the watch list: %s", e)
        self.radar = Radar(OuiTable(cfg["radar_oui"]), load_rules(cfg["radar_watch"]),
                           on_alert=lambda a: self.shell.notify("radar-alert", **a),
                           log_path=cfg["radar_log"])
        self.radar.alerts_on = self.brain.settings.radar_alerts
        self.radar.load_ignored(load_json(cfg["radar_ignore"], []))
        self.radar.on_ignored_change = lambda: save_json(cfg["radar_ignore"], list(self.radar.ignored.values()))
        self.radar_links: dict = {}            # path -> [JsonLink, role]
        self._radar_watching = False
        self.shell.on_radar = self._radar_msg
        self.shell.on_hv = lambda msg: self.hv.watch(msg.get("action") == "watch" and msg.get("on"))
        self._nav_available = None
        self._last_phones = None

    def now(self) -> float:
        return self.loop.time()

    def emit(self, ev) -> None:
        self.queue.put_nowait(ev)

    def _check_ready(self) -> None:
        shell_ok = self.shell.ready or not self.cfg["require_shell"]
        if self.fcp.link.up and shell_ok and not self._pi_ready_sent:
            self._pi_ready_sent = True
            self.emit(state.PiReady())

    # --- phones: FastCarPlay's events to the shell, the shell's actions to FastCarPlay ---

    def _fastcarplay_up(self) -> None:
        self._volume_cmds(self.volume.start())
        self._phone_cmds(self.phones.start(self.now()))
        self._check_ready()

    def _fastcarplay_msg(self, msg: dict) -> None:
        ev = msg.get("event")
        if ev == "media" and isinstance(msg.get("json"), str):
            self.ipod.media(msg["json"])
        elif ev == "audio" and msg.get("kind") == "media":
            self._phone_playing = bool(msg.get("start"))
            self.ipod.playing(self._phone_playing)
            if self._phone_playing:
                # The phone took over: the Pi's player pauses, SYNC shows the phone's track.
                if self._pi_playing:
                    self.shell.notify("music-pause")
                self.ipod.set_active("phone")
        self._phone_cmds(self.phones.on_event(msg, self.now()))

    def _phone_action(self, msg: dict) -> None:
        self._phone_cmds(self.phones.on_action(msg, self.now()))

    # --- the two players behind SYNC: the phone and the Pi's own ---

    SHELL_KEYS = {"play": "play", "pause": "pause", "play-toggle": "toggle", "next": "next",
                  "previous": "prev"}

    def _sync_key(self, key: str) -> None:
        """SYNC's play controls go to whichever player SYNC is showing."""
        if self.ipod.active == "pi":
            self.shell.notify("music-key", key=self.SHELL_KEYS.get(key, key))
        else:
            self.fcp.key(key)

    def _pi_music(self, msg: dict) -> None:
        playing = bool(msg.get("playing"))
        started = playing and not self._pi_playing
        self._pi_playing = playing
        if started:
            if self._phone_playing:
                self.fcp.key("pause")
            self.ipod.set_active("pi")
            self.emit(state.MusicPlaying(True))
        self.ipod.pi_track(msg)

    # --- volume ---

    def _io_msg(self, msg: dict) -> None:
        t = msg.get("t")
        # The radio's volume, once the node (or glue) decodes it from MS-CAN.
        if t == "volume" and isinstance(msg.get("level"), int):
            self._volume_cmds(self.volume.on_level(msg["level"], self.now()))
        elif t == "car":
            if "dtcs" in msg and self._scanning:
                self._codes(msg)                                 # the sim's fake car answering a scan
            else:
                self._car_update(msg)
        elif t == "can" and isinstance(msg.get("id"), int):
            try:
                data = bytes.fromhex(str(msg.get("data", "")))
            except ValueError:
                return
            values = candecode.decode(msg["id"], data)
            if values:
                self._car_update(values)

    # --- car data (plan §14) ---

    def _car_update(self, data: dict) -> None:
        for ev in self.vehicle.update(data):
            self.emit(ev)
        snap = self.vehicle.snapshot()
        if snap != self._last_car:
            self._last_car = snap
            self.shell.send("car", **snap)

    # --- trouble codes (the codes page) ---

    def _dtc(self, msg: dict) -> None:
        """From the shell: {"action": "read" | "clear" | "ignore" | "unignore", "code": "P0420"
        or "" for all}. Clearing goes to the OBD adapter, or to the I/O node fake in the sim."""
        action, code = msg.get("action"), (msg.get("code") or "").upper() or None
        log.info("dtc %s %s", action, code or "")
        if action in ("ignore", "unignore") and code:
            ignored = set(self.vehicle.dtc_ignored)
            (ignored.add if action == "ignore" else ignored.discard)(code)
            self._car_update({"dtc_ignored": sorted(ignored)})
            self._save_settings()
            return
        links = [o for o in (self.obd_can, self.obd) if o.iface_or_path]
        if action == "read":                                 # a scan (the codes page's Scan)
            self._scanning = True
            for o in links:
                o.read_codes()
            if not links:
                self.io.send("dtc-read")                        # the sim's fake car
        elif action == "clear":
            if links:
                links[0].clear(code)
            else:
                self.io.send("dtc-clear", code=code)            # the sim's fake car

    def _codes(self, update: dict) -> None:
        """Codes read from the car: into the car state, and the answer to a scan."""
        self._car_update(update)
        if self._scanning:
            self._scanning = False
            self.shell.send("dtc-result", action="read", ok=True, count=len(update.get("dtcs", [])))

    def _dtc_result(self, result: dict) -> None:
        self.shell.send("dtc-result", **result)

    # --- the desktop (plan §3) ---

    def _desktop_status(self, **extra) -> None:
        self.shell.send("desktop", passcode_set=self.passcode.is_set,
                        locked_for=round(self.passcode.locked_for(self.now())), **extra)

    def _desktop_msg(self, msg: dict) -> None:
        """From the passcode page: set it (first use), unlock, or change it (Settings)."""
        action, code, now = msg.get("action"), msg.get("code"), self.now()
        if action == "set" and not self.passcode.is_set:
            if not valid_code(code):
                return self._desktop_status(error="The passcode is 4 to 8 digits")
            self.passcode.set(code)
            log.info("desktop passcode set")
            self._desktop_status(ok=True)
            self.emit(state.DesktopUnlocked())
        elif action == "unlock":
            if self.passcode.check(code, now):
                self._desktop_status(ok=True)
                self.emit(state.DesktopUnlocked())
            else:
                locked = self.passcode.locked_for(now)
                self._desktop_status(error=f"Locked for {round(locked)} s" if locked
                                     else "Wrong passcode")
        elif action == "change":
            new = msg.get("new")
            if not self.passcode.check(code, now):
                return self._desktop_status(error="Wrong passcode")
            if not valid_code(new):
                return self._desktop_status(error="The passcode is 4 to 8 digits")
            self.passcode.set(new)
            log.info("desktop passcode changed")
            self._desktop_status(ok=True)
        else:
            self._desktop_status()

    def _desktop_ended(self) -> None:
        self.emit(state.DesktopEnded())
        # anything added from the desktop stays off autoconnect, and the list is fresh
        self.loop.create_task(self.wifi.refresh(rescan=False))

    def _radar_line(self, path: str, msg: dict) -> None:
        entry = self.radar_links[path]
        t = msg.get("t")
        if t == "hello":
            role = "hunt" if msg.get("role") == "hunt" else "main"
            if entry[1] != role:
                log.info("radar: %s is the %s node", path, role)
                entry[1] = role
                self._radar_roles()
                if role == "hunt" and self.radar.lock:
                    self._radar_lock_send()
        elif t == "seen":
            if entry[1] == "hunt":
                self.radar.seen_dir(msg, self.now())
            else:
                self.radar.seen(msg, self.now())
        elif t == "stats" and entry[1] == "main":
            self.radar.stats = {k: v for k, v in msg.items() if k != "t"}

    def _radar_roles(self) -> None:
        up = [(l.up, role) for l, role in self.radar_links.values()]
        self.radar.node_up = any(u and r == "main" for u, r in up)
        was, self.radar.hunt_up = self.radar.hunt_up, any(u and r == "hunt" for u, r in up)
        if was != self.radar.hunt_up:
            log.info("radar: hunting antenna %s", "plugged in" if self.radar.hunt_up else "gone")

    async def _radar_discover(self) -> None:
        """Radar nodes come and go (the hunting one is plugged in when wanted): look for them
        every few seconds and keep a link to each."""
        import glob
        while True:
            for pattern in self.cfg["radar_nodes"]:
                for path in sorted(glob.glob(pattern)) or ([pattern] if not any(c in pattern for c in "*?[") else []):
                    if path in self.radar_links:
                        continue
                    link = JsonLink(f"radar {os.path.basename(path)}", path,
                                    lambda m, p=path: self._radar_line(p, m),
                                    on_up=self._radar_roles, on_down=self._radar_roles)
                    self.radar_links[path] = [link, "main"]
                    self.loop.create_task(link.run())
            self._radar_roles()
            await asyncio.sleep(3.0)

    def _radar_msg(self, msg: dict) -> None:
        """The radar page: open/closed, lock onto a device (the hunting node stays on its
        channel), unlock."""
        action = msg.get("action")
        if action == "watch":
            self._radar_watching = bool(msg.get("on"))
        elif action == "lock" and msg.get("mac"):
            self.radar.lock = (str(msg.get("kind")), str(msg["mac"]).lower())
            self._radar_lock_send()
        elif action == "unlock":
            self.radar.lock = None
            self._radar_lock_send()
        elif action == "ignore" and msg.get("mac"):
            self.radar.ignore(str(msg.get("kind")), str(msg["mac"]))
        elif action == "ignore-near":
            log.info("radar: ignored %d nearby devices", self.radar.ignore_near())
        elif action == "unignore" and msg.get("mac"):
            self.radar.unignore(str(msg["mac"]))
        elif action == "ignore-clear":
            self.radar.clear_ignored()

    def _radar_lock_send(self) -> None:
        d = self.radar.devices.get(self.radar.lock) if self.radar.lock else None
        cmd = {"t": "lock", "ch": d.ch} if d and d.kind != "ble" and d.ch else {"t": "hop"}
        for link, role in self.radar_links.values():
            if role == "hunt":
                link.send(cmd)

    async def _radar_page(self) -> None:
        """Expire old devices; while the radar page is open, send it the list every second."""
        while True:
            await asyncio.sleep(1.0)
            self.radar.expire(self.now())
            self.radar.alerts_on = self.brain.settings.radar_alerts
            self.radar.show_cars = self.brain.settings.radar_show_cars
            if self._radar_watching:
                self.shell.notify("radar", **self.radar.snapshot(self.now()))

    def _park_cal(self, msg: dict) -> None:
        """The parking boxes' calibration from the camera page's Adjust mode (shell-defined
        fields: corners, bumper width, range, band edges): kept on /data, sent back."""
        values = msg.get("values")
        if not isinstance(values, dict):
            return
        try:
            save_json(self.cfg["park_overlay"], values)
        except OSError as e:
            log.error("can't save the parking overlay: %s", e)
        self.shell.send("park-cal", values=values)

    def _save_settings(self) -> None:
        try:
            save_json(self.cfg["settings_store"],
                      {**{n: getattr(self.brain.settings, n) for n in state.USER_SETTINGS},
                       "dtc_ignored": list(self.vehicle.dtc_ignored)})
        except OSError as e:
            log.error("can't save settings: %s", e)

    def _obd_values(self, values: dict) -> None:
        update = {"gauges": values}
        if "speed_mph" in values:
            update["speed_mph"] = values["speed_mph"]
        self._car_update(update)

    def _shell_volume(self, msg: dict) -> None:
        t = msg.get("t")
        if t == "volume-level" and isinstance(msg.get("level"), int):
            # read off the captured factory picture
            self._volume_cmds(self.volume.on_level(msg["level"], self.now()))
        elif t == "volume-set":
            if isinstance(msg.get("main"), int):
                self._volume_cmds(self.volume.set_main(msg["main"], self.now()))
            for which in ("nav", "siri"):
                if isinstance(msg.get(which), (int, float)):
                    self._volume_cmds(self.volume.set_relative(which, msg[which]))

    def _volume_cmds(self, cmds: list) -> None:
        for cmd in cmds:
            match cmd:
                case ("press", button):
                    self.io.press(button, ms=100)
                case ("gain", stream, value):
                    self.fcp.command("gain", stream=stream, value=round(value, 3))
                case ("save",):
                    try:
                        save_json(self.cfg["volume_store"], self.volume.saved())
                    except OSError as e:
                        log.error("can't save volume: %s", e)
                case ("popup", info):
                    # Only on our screens: on factory screens the radio shows its own.
                    if self.brain.display != state.PI:
                        continue
                    if self.cfg["volume_top_fallback"]:
                        self.gw.top([f"Volume {info['level']}"], timeout=2.0)
                    else:
                        self.shell.notify("volume", **info)

    # --- Settings page ---

    def _setting(self, msg: dict) -> None:
        name, value = msg.get("name"), msg.get("value")
        if name not in state.USER_SETTINGS or not isinstance(value, bool):
            log.warning("bad setting %s", msg)
            return
        setattr(self.brain.settings, name, value)
        log.info("setting %s = %s", name, value)
        self._save_settings()
        self._send_settings()

    def _send_settings(self) -> None:
        self._nav_available = self.gw.direct_source_select
        self.shell.send("settings",
                        values={n: getattr(self.brain.settings, n) for n in state.USER_SETTINGS},
                        nav_available=self._nav_available, version=self.cfg["version"])

    def _phone_cmds(self, cmds: list) -> None:
        """Carry out the phone policy's commands, save the list if it changed, update the shell."""
        for cmd, fields in cmds:
            log.info("  phones -> %s %s", cmd, json.dumps(fields) if fields else "")
            self.fcp.command(cmd, **fields)
        if self.phones.changed:
            self.phones.changed = False
            try:
                self.store.save(self.phones.phones)
            except OSError as e:
                log.error("can't save phones: %s", e)
        snap = self.phones.snapshot()
        if snap != self._last_phones:
            self._last_phones = snap
            self.shell.send("phones", **snap)

    async def run(self) -> None:
        tasks = [self.io.run(), self.gw.run(), self.fcp.run(), self.shell.run(), self.ipod.run(), self.obd.run(), self.obd_can.run(),
                 self.wifi.run(), self.hv.run(), self._radar_discover(), self._radar_page(),
                 self._ticks(),
                 self._events()]
        await asyncio.gather(*tasks)

    async def _ticks(self) -> None:
        while True:
            await asyncio.sleep(self.cfg["tick"])
            self.emit(state.Tick(now=self.now()))

    async def _events(self) -> None:
        while True:
            ev = await self.queue.get()
            if isinstance(ev, state.Tick):
                self._phone_cmds(self.phones.tick(ev.now))
                self._volume_cmds(self.volume.tick(ev.now))
            elif isinstance(ev, state.AudioEvent) and ev.kind == "call":
                self._volume_cmds(self.volume.call(ev.start, self.now()))
            elif isinstance(ev, state.AudioEvent) and ev.kind == "siri":
                self._volume_cmds(self.volume.siri_on(ev.start))
            if isinstance(ev, state.SourceChanged):
                self.sources.source_changed(ev.source)
            self.brain.settings.direct_source_select = self.gw.direct_source_select
            if self._nav_available != self.gw.direct_source_select:
                self._send_settings()
            before = (self.brain.display, self.brain.page)
            cmds = self.brain.handle(ev)
            if isinstance(ev, state.PhoneDisconnected):
                self.ipod.phone_gone()
            if not isinstance(ev, (state.Tick, state.CarSpeed)) or cmds:
                log.info("%s %s", type(ev).__name__, _fields(ev))
            for cmd in cmds:
                self.do(cmd)
            if (self.brain.display, self.brain.page) != before:
                log.info("display %s / %s", self.brain.display, self.brain.page)

    def do(self, cmd) -> None:
        log.info("  -> %s %s", type(cmd).__name__, _fields(cmd))
        match cmd:
            case state.IoReady():
                self.io.start_heartbeat()
            case state.SetMux(to=to):
                self.io.send("mux", to=to)
            case state.SetTouch(to=to):
                self.io.send("touch", to=to)
            case state.SetUsb(mode=mode):
                self.io.send("usb", mode=mode)
            case state.PhoneStatus(connected=c):
                self.io.send("phone", connected=c)
            case state.SelectSource(source=s):
                self.sources.select(s)
            case state.CancelSource():
                self.sources.cancel()
            case state.SendKey(key=k):
                self.fcp.key(k)
            case state.DonglePair():
                self.fcp.command("pair")
            case state.ShowPage(page=p):
                self.shell.send("page", name=p)
            case state.Focus(window=w):
                self.wm.focus(w)
                if w == "carplay":       # the shell knows too (its CarPlay page is a backdrop)
                    self.shell.send("page", name="carplay")
            case state.SetOverlay(on=on):
                self.shell.send("overlay", on=on)
            case state.EndRap():
                self.io.send("rap-end")
            case state.StartDesktop():
                self.desktop.start()
            case state.StopDesktop():
                self.desktop.stop()
            case state.Shutdown():
                self.desktop.stop()
                self.io.send("shutdown-ok")
                if self.cfg["poweroff_command"]:
                    subprocess.Popen(self.cfg["poweroff_command"])
            case _:
                log.warning("unhandled command %s", cmd)


def _fields(obj) -> str:
    """An event or command's fields for the log. Never raises: logging must not take glue down."""
    d = asdict(obj)
    if not d:
        return ""
    def plain(x):
        return sorted(x) if isinstance(x, (set, frozenset)) else str(x)
    return json.dumps(d, default=plain)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", help="JSON config file")
    ap.add_argument("--sim", metavar="DIR", help="use the fakes' sockets in DIR")
    ap.add_argument("--no-shell", action="store_true",
                    help="don't wait for the shell before the Pi counts as ready")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    cfg = sim_config(args.sim) if args.sim else dict(DEFAULTS)
    if args.config:             # with --sim too: e.g. the real desktop and window focus in a nested sim
        with open(args.config) as f:
            cfg.update(json.load(f))

    if args.no_shell:
        cfg["require_shell"] = False

    async def go():
        await Glue(cfg).run()
    try:
        asyncio.run(go())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
