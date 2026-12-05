"""OBD-II gauges for the PCM (plan §14), over HS-CAN at the back of the OBD port.

Two ways in, chosen in glue.json:
- `obd_can`: a SocketCAN interface (USB-CAN adapter wired into the back of the OBD port), glue
  sending single-frame ISO-TP requests to the PCM itself. The install path.
- `obd_port`: an ELM327-type adapter (OBDLink) on a serial port. Handy on the bench.

Standard mode 01 PIDs, polled round-robin at a capped rate, only while the car is on. Ford mode
22 values (hybrid battery detail) get added to PIDS once found. Both off unless configured.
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
    # The PCM reports metric; the car's values are kept in US units (mph, °F) from here on.
    Pid("speed_mph", 0x01, 0x0D, 1, lambda d: d[0] * 0.621371),
    Pid("load_pct", 0x01, 0x04, 1, lambda d: d[0] * 100 / 255),
    Pid("pedal_pct", 0x01, 0x49, 1, lambda d: d[0] * 100 / 255),    # accelerator pedal position D
    Pid("coolant_f", 0x01, 0x05, 1, lambda d: (d[0] - 40) * 9 / 5 + 32, every=10),
    Pid("intake_f", 0x01, 0x0F, 1, lambda d: (d[0] - 40) * 9 / 5 + 32, every=10),
    Pid("fuel_pct", 0x01, 0x2F, 1, lambda d: d[0] * 100 / 255, every=20),
    Pid("volts", 0x01, 0x42, 2, lambda d: (d[0] * 256 + d[1]) / 1000, every=10),
    Pid("ambient_f", 0x01, 0x46, 1, lambda d: (d[0] - 40) * 9 / 5 + 32, every=20),
    Pid("hybrid_soc_pct", 0x01, 0x5B, 1, lambda d: d[0] * 100 / 255, every=5),
)

INIT = ("ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATSP6", "ATAT1")


def parse_frame(pid: Pid, data: bytes) -> Optional[float]:
    """A single-frame ISO-TP reply from the PCM (8 bytes: length, 0x40+mode, pid, data...)."""
    if len(data) < 3 + pid.nbytes or data[1] != pid.mode + 0x40 or data[2] != pid.pid:
        return None
    try:
        return round(float(pid.fn(data[3:3 + pid.nbytes])), 2)
    except (ValueError, ZeroDivisionError):
        return None


def request_frame(pid: Pid) -> bytes:
    return bytes([0x02, pid.mode, pid.pid, 0x55, 0x55, 0x55, 0x55, 0x55])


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


PCM_REQ, PCM_RESP = 0x7E0, 0x7E8
TESTER_IDS = frozenset(range(0x7E0, 0x7E8)) | {0x7DF}
FOREIGN_PAUSE = 30.0         # s to stay quiet after another tester's request


class ObdCan:
    """OBD over SocketCAN (Linux only). Pauses while another tester (scan tool, FORScan) is
    talking, so the port stays usable."""

    MAX_RATE = 10.0
    REPLY_TIMEOUT = 0.1

    def __init__(self, iface: Optional[str], on_values: Callable[[dict], None],
                 enabled: Callable[[], bool]):
        self.iface, self.on_values, self.enabled = iface, on_values, enabled
        self.unsupported: set[str] = set()
        self.misses: dict[str, int] = {}
        self.quiet_until = 0.0

    async def run(self) -> None:
        if not self.iface:
            return
        import socket
        loop = asyncio.get_running_loop()
        while True:
            try:
                sock = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
                sock.bind((self.iface,))
                sock.setblocking(False)
                log.info("obd: on %s", self.iface)
                await self._poll(sock, loop)
            except OSError as e:
                log.warning("obd %s: %s", self.iface, e)
            await asyncio.sleep(3)

    def seen(self, can_id: int, now: float, ours: bool) -> None:
        """Every frame read: another tester's request quiets us for a while."""
        if can_id in TESTER_IDS and not ours:
            if now >= self.quiet_until:
                log.info("obd: another tester on the port, pausing")
            self.quiet_until = now + FOREIGN_PAUSE

    async def _poll(self, sock, loop) -> None:
        import struct
        fmt = "=IB3x8s"
        n = 0
        while True:
            if not self.enabled() or loop.time() < self.quiet_until:
                await self._drain(sock, loop, 0.5, fmt, None)
                continue
            for pid in PIDS:
                if pid.name in self.unsupported or n % pid.every:
                    continue
                if loop.time() < self.quiet_until:
                    break
                req = request_frame(pid)
                await loop.sock_sendall(sock, struct.pack(fmt, PCM_REQ, 8, req))
                value = await self._drain(sock, loop, self.REPLY_TIMEOUT, fmt, pid)
                if value is None:
                    self.misses[pid.name] = self.misses.get(pid.name, 0) + 1
                    if self.misses[pid.name] >= 5:
                        self.unsupported.add(pid.name)
                        log.info("obd: %s not answered, dropping it", pid.name)
                else:
                    self.misses[pid.name] = 0
                    self.on_values({pid.name: value})
                await asyncio.sleep(1 / self.MAX_RATE)
            n += 1

    async def _drain(self, sock, loop, timeout, fmt, pid) -> Optional[float]:
        """Read frames for up to `timeout`; returns `pid`'s value if its reply came."""
        import struct
        end = loop.time() + timeout
        while (left := end - loop.time()) > 0:
            try:
                frame = await asyncio.wait_for(loop.sock_recv(sock, 16), timeout=left)
            except asyncio.TimeoutError:
                return None
            can_id, _, data = struct.unpack(fmt, frame)
            can_id &= 0x1FFFFFFF
            # Our own requests aren't echoed back to the sending socket (no loopback to self).
            self.seen(can_id, loop.time(), ours=False)
            if pid is not None and can_id == PCM_RESP:
                v = parse_frame(pid, data)
                if v is not None:
                    return v
        return None
