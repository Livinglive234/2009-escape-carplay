"""OBD-II gauges for the PCM (plan §14), over HS-CAN at the back of the OBD port.

Two ways in, chosen in glue.json:
- `obd_can`: a SocketCAN interface (USB-CAN adapter wired into the back of the OBD port), glue
  sending single-frame ISO-TP requests to the PCM itself. The install path.
- `obd_port`: an ELM327-type adapter (OBDLink) on a serial port. Handy on the bench.

Standard mode 01 PIDs, polled round-robin at a capped rate, only while the car is on. Ford mode
22 values (hybrid battery detail) get added to PIDS once found. Both off unless configured.

Trouble codes (the Car page's hood, the codes page): stored (mode 03), pending (07) and permanent
(0A) codes and the check engine light (mode 01 PID 01), read every minute and on request.
Clearing: all codes with mode 04 (the OBD way: it can't pick one); one code with UDS
ClearDiagnosticInformation (0x14) and that code, which a module may refuse.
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

# A PID that keeps not answering is skipped for the rest of the drive (retried at the next key-on,
# or after a pause for another tester). Speed is never skipped: the desktop's parked check needs it.
MISSES_TO_SKIP = 5
NEVER_SKIP = frozenset({"speed_mph"})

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
                 enabled: Callable[[], bool], on_codes: Optional[Callable[[dict], None]] = None,
                 on_result: Optional[Callable[[dict], None]] = None):
        self.path, self.on_values, self.enabled = path, on_values, enabled
        self.on_codes, self.on_result = on_codes, on_result
        self.unsupported: set[str] = set()
        self.misses: dict[str, int] = {}
        self.jobs: list = []
        self.codes_at = -CODES_EVERY

    def read_codes(self) -> None:
        self.jobs.append(("read",))

    def clear(self, code: Optional[str]) -> None:
        self.jobs.append(("clear", code))

    def ask(self, req_id: int, resp_id: int, payload: bytes) -> "asyncio.Future":
        """Requests to other modules go through the CAN adapter only (ObdCan.ask): None here."""
        fut = asyncio.get_running_loop().create_future()
        fut.set_result(None)
        return fut

    @property
    def iface_or_path(self) -> Optional[str]:
        return self.path

    async def _job(self, fd: int, job) -> None:
        loop = asyncio.get_running_loop()
        if job[0] == "read":
            self.codes_at = loop.time()
            dtcs = []
            for mode, kind in CODE_MODES:
                payload = elm_payload(await self._ask(fd, f"{mode:02X}", timeout=2.0))
                dtcs += [{"code": c, "kind": kind} for c in codes_from_payload(payload, mode)]
            mil = mil_from_pid01(elm_payload(await self._ask(fd, "0101")))
            if self.on_codes:
                self.on_codes({"dtcs": dtcs, "mil": bool(mil)})
        elif job[0] == "clear":
            code = job[1]
            reply = elm_payload(await self._ask(fd, clear_request(code).hex().upper(), timeout=3.0))
            log.info("obd: clear %s -> %s", code or "all codes", reply.hex() or "no answer")
            if self.on_result:
                self.on_result({"action": "clear", "code": code,
                                "ok": bool(reply) and reply[0] in (0x44, 0x54),
                                "refused": bool(reply) and reply[0] == 0x7F})
            self.jobs.append(("read",))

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
            loop = asyncio.get_running_loop()
            n = 0
            self.unsupported.clear()
            self.misses.clear()
            while True:
                if not self.enabled():
                    self.unsupported.clear()        # retried at the next key-on
                    self.misses.clear()
                    await asyncio.sleep(1)
                    continue
                if self.on_codes and loop.time() - self.codes_at >= CODES_EVERY:
                    self.jobs.append(("read",))
                while self.jobs:
                    await self._job(fd, self.jobs.pop(0))
                for pid in PIDS:
                    if pid.name in self.unsupported or n % pid.every:
                        continue
                    reply = await self._ask(fd, f"{pid.mode:02X}{pid.pid:02X}")
                    value = parse(pid, reply)
                    if value is None and "NO DATA" in reply:
                        note_miss(self, pid.name)
                    elif value is not None:
                        self.misses[pid.name] = 0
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


def note_miss(poller, name: str) -> None:
    """A PID didn't answer: skip it for this drive after MISSES_TO_SKIP in a row."""
    poller.misses[name] = poller.misses.get(name, 0) + 1
    if poller.misses[name] >= MISSES_TO_SKIP and name not in NEVER_SKIP:
        poller.unsupported.add(name)
        log.info("obd: %s not answering, skipped until the next key-on", name)


# --- trouble codes ---------------------------------------------------------------------------

CODE_MODES = ((0x03, "stored"), (0x07, "pending"), (0x0A, "permanent"))
CODES_EVERY = 60.0           # s between reads


def dtc_code(b1: int, b2: int) -> str:
    """Two OBD bytes -> "P0420" (letter from the top two bits, then four hex digits)."""
    return "PCBU"[b1 >> 6] + f"{(b1 >> 4) & 3}{b1 & 0xF:X}{b2 >> 4:X}{b2 & 0xF:X}"


def code_bytes(code: str) -> bytes:
    """"P0420" -> its two OBD bytes."""
    hi = "PCBU".index(code[0].upper()) << 6 | int(code[1]) << 4 | int(code[2], 16)
    return bytes([hi, int(code[3:5], 16)])


def codes_from_payload(payload: bytes, service: int) -> list:
    """A reply's payload (service byte 0x40+mode first; on CAN a count, then code pairs)."""
    if len(payload) < 2 or payload[0] != service + 0x40:
        return []
    body = payload[2:] if (len(payload) - 2) % 2 == 0 else payload[1:]   # with or without a count
    out = []
    for i in range(0, len(body) - 1, 2):
        if body[i] or body[i + 1]:
            out.append(dtc_code(body[i], body[i + 1]))
    return out


def mil_from_pid01(payload: bytes) -> Optional[bool]:
    """Mode 01 PID 01: bit 7 of its first data byte is the check engine light."""
    if len(payload) < 3 or payload[0] != 0x41 or payload[1] != 0x01:
        return None
    return bool(payload[2] & 0x80)


def elm_payload(text: str) -> bytes:
    """An ELM327 reply (spaces or not, multi-frame lines "0: ..." "1: ...") -> its bytes."""
    lines = [ln.strip() for ln in text.replace("\r", "\n").split("\n") if ln.strip()]
    hexes = []
    for ln in lines:
        if ":" in ln:
            ln = ln.split(":", 1)[1]
        elif re.fullmatch(r"[0-9A-Fa-f]{3}", ln.replace(" ", "")):
            continue                                    # the total length line of a long reply
        h = ln.replace(" ", "")
        if re.fullmatch(r"([0-9A-Fa-f]{2})+", h):
            hexes.append(h)
    try:
        return bytes.fromhex("".join(hexes))
    except ValueError:
        return b""


def clear_request(code: Optional[str]) -> bytes:
    """Mode 04 (all codes), or UDS 0x14 with one code (its two bytes and a 00 failure type)."""
    return bytes([0x04]) if not code else bytes([0x14]) + code_bytes(code) + b"\x00"


PCM_REQ, PCM_RESP = 0x7E0, 0x7E8
TESTER_IDS = frozenset(range(0x7E0, 0x7E8)) | {0x7DF}
FOREIGN_PAUSE = 30.0         # s to stay quiet after another tester's request


class ObdCan:
    """OBD over SocketCAN (Linux only). Pauses while another tester (scan tool, FORScan) is
    talking, so the port stays usable."""

    MAX_RATE = 10.0
    REPLY_TIMEOUT = 0.1

    def __init__(self, iface: Optional[str], on_values: Callable[[dict], None],
                 enabled: Callable[[], bool], on_codes: Optional[Callable[[dict], None]] = None,
                 on_result: Optional[Callable[[dict], None]] = None):
        self.iface, self.on_values, self.enabled = iface, on_values, enabled
        self.on_codes, self.on_result = on_codes, on_result
        self.unsupported: set[str] = set()
        self.misses: dict[str, int] = {}
        self.quiet_until = 0.0
        self.jobs: list = []              # ("read",), ("clear", code or None), ("ask", ...)
        self.codes_at = -CODES_EVERY

    def read_codes(self) -> None:
        self.jobs.append(("read",))

    def clear(self, code: Optional[str]) -> None:
        self.jobs.append(("clear", code))

    def ask(self, req_id: int, resp_id: int, payload: bytes) -> "asyncio.Future":
        """Any diagnostic request to any module (e.g. Ford mode 22 to the BECM): a future for
        the reply's payload, or None (no answer, the car off, or another tester on the port)."""
        fut = asyncio.get_running_loop().create_future()
        if not self.iface:
            fut.set_result(None)
        else:
            self.jobs.append(("ask", req_id, resp_id, payload, fut))
        return fut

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
        was_live = False
        while True:
            live = self.enabled() and loop.time() >= self.quiet_until
            if live and not was_live:
                self.unsupported.clear()            # a new key cycle, or a pause just ended
                self.misses.clear()
            was_live = live
            if not live:
                for job in [j for j in self.jobs if j[0] == "ask"]:   # nobody waits on a paused port
                    self.jobs.remove(job)
                    if not job[4].done():
                        job[4].set_result(None)
                await self._drain(sock, loop, 0.5, fmt, None)
                continue
            if self.on_codes and loop.time() - self.codes_at >= CODES_EVERY:
                self.jobs.append(("read",))
            while self.jobs and loop.time() >= self.quiet_until:
                await self._job(sock, loop, fmt, self.jobs.pop(0))
            for pid in PIDS:
                if pid.name in self.unsupported or n % pid.every:
                    continue
                if loop.time() < self.quiet_until:
                    break
                req = request_frame(pid)
                await loop.sock_sendall(sock, struct.pack(fmt, PCM_REQ, 8, req))
                value = await self._drain(sock, loop, self.REPLY_TIMEOUT, fmt, pid)
                if value is None:
                    note_miss(self, pid.name)
                else:
                    self.misses[pid.name] = 0
                    self.on_values({pid.name: value})
                await asyncio.sleep(1 / self.MAX_RATE)
            n += 1

    @property
    def iface_or_path(self) -> Optional[str]:
        return self.iface

    async def _job(self, sock, loop, fmt, job) -> None:
        if job[0] == "read":
            self.codes_at = loop.time()
            dtcs = []
            for mode, kind in CODE_MODES:
                reply = await self._request(sock, loop, fmt, bytes([mode]))
                dtcs += [{"code": c, "kind": kind} for c in codes_from_payload(reply or b"", mode)]
            mil = mil_from_pid01(await self._request(sock, loop, fmt, bytes([0x01, 0x01])) or b"")
            if self.on_codes:
                self.on_codes({"dtcs": dtcs, "mil": bool(mil)})
        elif job[0] == "ask":
            _, req_id, resp_id, payload, fut = job
            reply = await self._request(sock, loop, fmt, payload, req_id=req_id, resp_id=resp_id)
            if not fut.done():
                fut.set_result(reply)
        elif job[0] == "clear":
            code = job[1]
            reply = await self._request(sock, loop, fmt, clear_request(code))
            ok = bool(reply) and reply[0] in (0x44, 0x54)
            log.info("obd: clear %s -> %s", code or "all codes", reply.hex() if reply else "no answer")
            if self.on_result:
                self.on_result({"action": "clear", "code": code, "ok": ok,
                                "refused": bool(reply) and reply[0] == 0x7F})
            self.jobs.append(("read",))

    async def _request(self, sock, loop, fmt, payload: bytes, timeout: float = 1.0,
                       req_id: int = PCM_REQ, resp_id: int = PCM_RESP) -> Optional[bytes]:
        """One ISO-TP request to a module (the PCM by default) and its reply, single- or
        multi-frame. A "response pending" (7F xx 78) extends the wait."""
        import struct
        await loop.sock_sendall(sock, struct.pack(fmt, req_id, 8,
                                                  bytes([len(payload)]) + payload.ljust(7, b"\0")))
        end = loop.time() + timeout
        data, want = b"", None
        while (left := end - loop.time()) > 0:
            try:
                frame = await asyncio.wait_for(loop.sock_recv(sock, 16), timeout=left)
            except asyncio.TimeoutError:
                return None
            can_id, _, d = struct.unpack(fmt, frame)
            can_id &= 0x1FFFFFFF
            self.seen(can_id, loop.time(), ours=False)
            if can_id != resp_id:
                continue
            kind = d[0] >> 4
            if kind == 0:                                           # single frame
                single = d[1:1 + (d[0] & 0xF)]
                if len(single) >= 3 and single[0] == 0x7F and single[2] == 0x78:
                    end = loop.time() + 2.0                          # response pending
                    continue
                return single
            if kind == 1:                                           # first frame: ask for the rest
                want = ((d[0] & 0xF) << 8) | d[1]
                data = d[2:8]
                await loop.sock_sendall(sock, struct.pack(fmt, req_id, 8, b"\x30\x00\x00" + b"\0" * 5))
            elif kind == 2 and want is not None:                    # consecutive frames
                data += d[1:8]
                if len(data) >= want:
                    return data[:want]
        return None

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
