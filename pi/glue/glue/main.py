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
from dataclasses import asdict

from . import state
from .links.fastcarplay import FastCarPlay
from .links.gateway import Gateway
from .links.ionode import IoNode
from .sources import SourceSelector

log = logging.getLogger("glue")

DEFAULTS = {
    "io_node": "/dev/io-node",
    "gateway": "/dev/can-gw",
    "fastcarplay_socket": "/run/fastcarplay/control.sock",
    "key_pipe": "/run/fastcarplay/keys",
    "shell_ready_without_shell": True,    # until the shell exists: Pi ready = FastCarPlay up
    "poweroff_command": ["systemctl", "poweroff"],
    "tick": 0.1,
}


def sim_config(run_dir: str) -> dict:
    return {**DEFAULTS,
            "io_node": os.path.join(run_dir, "io-node.sock"),
            "gateway": os.path.join(run_dir, "gateway.sock"),
            "fastcarplay_socket": os.path.join(run_dir, "fastcarplay.sock"),
            "key_pipe": os.path.join(run_dir, "keys"),
            "poweroff_command": None}


class Glue:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.loop = asyncio.get_running_loop()
        self.brain = state.Brain()
        self.queue: asyncio.Queue = asyncio.Queue()
        self.io = IoNode(cfg["io_node"], self.emit, self.now)
        self.gw = Gateway(cfg["gateway"])
        self.fcp = FastCarPlay(cfg["fastcarplay_socket"], cfg["key_pipe"], self.emit,
                               on_up=self._fastcarplay_up)
        self.sources = SourceSelector(press_media=lambda: self.io.press("media"),
                                      direct=self.gw.select_source)
        self._pi_ready_sent = False

    def now(self) -> float:
        return self.loop.time()

    def emit(self, ev) -> None:
        self.queue.put_nowait(ev)

    def _fastcarplay_up(self) -> None:
        if self.cfg["shell_ready_without_shell"] and not self._pi_ready_sent:
            self._pi_ready_sent = True
            self.emit(state.PiReady())

    async def run(self) -> None:
        tasks = [self.io.run(), self.gw.run(), self.fcp.run(), self._ticks(), self._events()]
        await asyncio.gather(*tasks)

    async def _ticks(self) -> None:
        while True:
            await asyncio.sleep(self.cfg["tick"])
            self.emit(state.Tick(now=self.now()))

    async def _events(self) -> None:
        while True:
            ev = await self.queue.get()
            if isinstance(ev, state.SourceChanged):
                self.sources.source_changed(ev.source)
            self.brain.settings.direct_source_select = self.gw.direct_source_select
            before = (self.brain.display, self.brain.page)
            cmds = self.brain.handle(ev)
            if not isinstance(ev, state.Tick) or cmds:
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
            case state.SendKey(key=k):
                self.fcp.key(k)
            case state.DonglePair():
                self.fcp.command("pair")
            case state.Focus() | state.ShowPage() | state.SetOverlay():
                pass   # shell and compositor links come next
            case state.Shutdown():
                self.io.send("shutdown-ok")
                if self.cfg["poweroff_command"]:
                    subprocess.Popen(self.cfg["poweroff_command"])
            case _:
                log.warning("unhandled command %s", cmd)


def _fields(obj) -> str:
    d = asdict(obj)
    return json.dumps(d) if d else ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", help="JSON config file")
    ap.add_argument("--sim", metavar="DIR", help="use the fakes' sockets in DIR")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    if args.sim:
        cfg = sim_config(args.sim)
    else:
        cfg = dict(DEFAULTS)
        if args.config:
            with open(args.config) as f:
                cfg.update(json.load(f))

    async def go():
        await Glue(cfg).run()
    try:
        asyncio.run(go())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
