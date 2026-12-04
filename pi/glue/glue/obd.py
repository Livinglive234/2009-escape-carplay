"""OBD-II gauges through an ELM327-type adapter at the OBD port (OBDLink: plan §14).

Standard mode 01 PIDs, polled round-robin at a capped rate, only while the car is on. Ford mode
22 values (hybrid battery detail) get added to PIDS once found. Disabled unless `obd_port` is
set in glue.json.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import termios
import tty
from dataclasses import dataclass
from typing import Callable, Optional

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Pid:
    name: str          # gauge name in Vehicle.gauges
    mode: int
    pid: int
    nbytes: int
    fn: Callable[[bytes], float]
    every: int = 1     # poll every Nth round (slow-changing values less often)


PIDS = (
    Pid("rpm", 0x01, 0x0C, 2, lambda d: (d[0] * 256 + d[1]) / 4),
    Pid("speed_kph", 0x01, 0x0D, 1, lambda d: d[0]),
    Pid("load_pct", 0x01, 0x04, 1, lambda d: d[0] * 100 / 255),
    Pid("coolant_c", 0x01, 0x05, 1, lambda d: d[0] - 40, every=10),
    Pid("intake_c", 0x01, 0x0F, 1, lambda d: d[0] - 40, every=10),
    Pid("fuel_pct", 0x01, 0x2F, 1, lambda d: d[0] * 100 / 255, every=20),
    Pid("volts", 0x01, 0x42, 2, lambda d: (d[0] * 256 + d[1]) / 1000, every=10),
    Pid("ambient_c", 0x01, 0x46, 1, lambda d: d[0] - 40, every=20),
    Pid("hybrid_soc_pct", 0x01, 0x5B, 1, lambda d: d[0] * 100 / 255, every=5),
)

INIT = ("ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATSP6", "ATAT1")


def parse(pid: Pid, text: str) -> Optional[float]:
    """An adapter reply ("410C1AF8", maybe with spaces or several lines) -> the value."""
    hexs = re.sub(r"[^0-9A-Fa-f]", "", text.replace("SEARCHING...", ""))
    want = f"{pid.mode + 0x40:02X}{pid.pid:02X}"
    i = hexs.upper().find(want)
    if i < 0:
        return None
    data = hexs[i + len(want): i + len(want) + 2 * pid.nbytes]
    if len(data) < 2 * pid.nbytes:
        return None
    try:
        return round(float(pid.fn(bytes.fromhex(data))), 2)
    except ValueError:
        return None


class ObdPoller:
    MAX_RATE = 10.0          # requests per second, all PIDs together

    def __init__(self, path: Optional[str], on_values: Callable[[dict], None],
                 enabled: Callable[[], bool]):
        self.path, self.on_values, self.enabled = path, on_values, enabled
        self.unsupported: set[str] = set()

    async def run(self) -> None:
        if not self.path:
            return
        while True:
            try:
                await self._session()
            except (OSError, asyncio.TimeoutError) as e:
                log.warning("obd: %s", e)
            await asyncio.sleep(3)

    async def _session(self) -> None:
        fd = os.open(self.path, os.O_RDWR | os.O_NOCTTY)
        try:
            tty.setraw(fd)
            attrs = termios.tcgetattr(fd)
            attrs[4] = attrs[5] = termios.B115200
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
            for cmd in INIT:
                await self._ask(fd, cmd, timeout=3.0)
            log.info("obd adapter ready on %s", self.path)
            n = 0
            while True:
                if not self.enabled():
                    await asyncio.sleep(1)
                    continue
                for pid in PIDS:
                    if pid.name in self.unsupported or n % pid.every:
                        continue
                    reply = await self._ask(fd, f"{pid.mode:02X}{pid.pid:02X}")
                    value = parse(pid, reply)
                    if value is None and "NO DATA" in reply:
                        self.unsupported.add(pid.name)
                        log.info("obd: %s not supported", pid.name)
                    elif value is not None:
                        self.on_values({pid.name: value})
                    await asyncio.sleep(1 / self.MAX_RATE)
                n += 1
        finally:
            os.close(fd)

    async def _ask(self, fd: int, cmd: str, timeout: float = 1.0) -> str:
        loop = asyncio.get_running_loop()
        os.write(fd, (cmd + "\r").encode())
        buf = b""
        end = loop.time() + timeout
        while b">" not in buf:
            if loop.time() > end:
                raise asyncio.TimeoutError(f"no answer to {cmd}")
            try:
                chunk = await asyncio.wait_for(loop.run_in_executor(None, os.read, fd, 256),
                                               timeout=end - loop.time())
            except asyncio.TimeoutError:
                raise asyncio.TimeoutError(f"no answer to {cmd}")
            buf += chunk
        return buf.decode(errors="replace").replace(">", "").strip()
