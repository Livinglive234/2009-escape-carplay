"""The desktop (plan §3): a full desktop session the user opens from Home while parked, behind a
4-8 digit passcode, set the first time it's asked for. Like SteamOS's desktop mode: logging out
of it comes back to the shell, and the car moving off logs it out at once.

`Passcode` keeps a salted PBKDF2 hash on /data (never the code). `DesktopSession` starts and
stops the session's process (a nested labwc on the Pi; a stand-in in the sim).
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import secrets
import signal
from typing import Callable, Optional, Sequence

from .store import load_json, save_json

log = logging.getLogger(__name__)

ITERATIONS = 200_000
MAX_TRIES = 5               # wrong codes in a row before a lockout
LOCKOUT = 60.0              # s, doubled for each lockout in a row


def valid_code(code) -> bool:
    return isinstance(code, str) and code.isdigit() and 4 <= len(code) <= 8


def _hash(code: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", code.encode(), salt, iterations)


class Passcode:
    def __init__(self, path: str):
        self.path = path
        self.data = load_json(path, {})
        self.fails = 0
        self.lockouts = 0
        self.locked_until = 0.0

    @property
    def is_set(self) -> bool:
        return bool(self.data.get("hash"))

    def locked_for(self, now: float) -> float:
        return max(0.0, self.locked_until - now)

    def set(self, code: str) -> None:
        if not valid_code(code):
            raise ValueError("the passcode is 4 to 8 digits")
        salt = os.urandom(16)
        self.data = {"salt": salt.hex(), "hash": _hash(code, salt, ITERATIONS).hex(),
                     "iterations": ITERATIONS}
        save_json(self.path, self.data)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        self.fails = self.lockouts = 0

    def check(self, code: str, now: float) -> bool:
        """True if right. Wrong MAX_TRIES times in a row: locked out for a while (no checks)."""
        if not self.is_set or self.locked_for(now) > 0:
            return False
        d = self.data
        ok = valid_code(code) and hmac.compare_digest(
            _hash(code, bytes.fromhex(d["salt"]), int(d.get("iterations", ITERATIONS))).hex(),
            d["hash"])
        if ok:
            self.fails = self.lockouts = 0
            return True
        self.fails += 1
        if self.fails >= MAX_TRIES:
            self.fails = 0
            self.locked_until = now + LOCKOUT * (2 ** self.lockouts)
            self.lockouts += 1
            log.warning("desktop passcode: %d wrong, locked for %.0f s", MAX_TRIES,
                        self.locked_for(now))
        return False


class DesktopSession:
    """The desktop's process, in its own process group so stopping it ends everything it
    started (terminal, browser, SSH sessions). `on_exit` fires when it ends for any reason.

    Some of what it starts leaves that group (sftp kioworkers start their own session, KDE apps
    can move into systemd scopes), so every process also carries ESCAPI_DESKTOP=<token> in its
    environment, which children inherit; after the session ends glue ends every process of
    this user that has it (Linux /proc; elsewhere only the group)."""

    MARKER = "ESCAPI_DESKTOP"

    def __init__(self, command: Optional[Sequence[str]], on_exit: Callable[[], None]):
        self.command = list(command) if command else None
        self.on_exit = on_exit
        self.proc: Optional[asyncio.subprocess.Process] = None
        self.token = ""

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    def start(self) -> None:
        if self.running:
            return
        if not self.command:
            log.error("no desktop command configured")
            self.on_exit()
            return
        asyncio.get_running_loop().create_task(self._run())

    async def _run(self) -> None:
        try:
            self.token = secrets.token_hex(8)
            env = {**os.environ, self.MARKER: self.token}
            self.proc = await asyncio.create_subprocess_exec(*self.command, env=env,
                                                             start_new_session=True)
        except OSError as e:
            log.error("desktop didn't start: %s", e)
            self.proc = None
            self.on_exit()
            return
        log.info("desktop started (pid %d)", self.proc.pid)
        rc = await self.proc.wait()
        log.info("desktop ended (%s)", rc)
        # whatever the session left running (kwalletd, kiod and the like outlive their D-Bus)
        # goes with it, or an open wallet would stay open after the log out
        self._sweep(self.proc.pid)
        self.on_exit()

    def stop(self) -> None:
        """Log out now: SIGTERM to the whole session, SIGKILL if it hasn't gone in 3 s."""
        if not self.running:
            return
        self._sweep(self.proc.pid)

    def _sweep(self, pgid: int) -> None:
        """SIGTERM the session's group and every marked process; SIGKILL what's left in 3 s."""
        self._signal(pgid, signal.SIGTERM)
        asyncio.get_running_loop().call_later(3.0, self._signal, pgid, signal.SIGKILL)

    def _signal(self, pgid: int, sig: int) -> None:
        try:
            os.killpg(pgid, sig)
        except (ProcessLookupError, PermissionError):
            pass
        for pid in marked_pids(self.MARKER, self.token):
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                pass


def marked_pids(name: str, token: str, proc: str = "/proc") -> list:
    """This user's processes whose environment has name=token (empty off Linux)."""
    if not token or not os.path.isdir(proc):
        return []
    want, me, found = f"{name}={token}".encode(), os.getuid(), []
    for entry in os.listdir(proc):
        if not entry.isdigit() or int(entry) == os.getpid():
            continue
        try:
            if os.stat(os.path.join(proc, entry)).st_uid != me:
                continue
            with open(os.path.join(proc, entry, "environ"), "rb") as f:
                if want in f.read().split(b"\0"):
                    found.append(int(entry))
        except OSError:
            continue
    return found
