"""JSON-lines connections: a Unix socket or a USB serial port, reconnecting forever."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import stat
import termios
import tty
from typing import Awaitable, Callable, Optional

log = logging.getLogger(__name__)

OnLine = Callable[[dict], Awaitable[None] | None]


async def open_path(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open a Unix socket, or a serial device (raw mode; USB CDC ignores the baud rate)."""
    if stat.S_ISSOCK(os.stat(path).st_mode):
        return await asyncio.open_unix_connection(path)
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    tty.setraw(fd)
    attrs = termios.tcgetattr(fd)
    attrs[2] |= termios.CLOCAL | termios.CREAD
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    rfile = os.fdopen(fd, "rb", buffering=0)          # closed with the read transport
    wfile = os.fdopen(os.dup(fd), "wb", buffering=0)
    await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), rfile)
    transport, protocol = await loop.connect_write_pipe(asyncio.streams.FlowControlMixin, wfile)
    writer = asyncio.StreamWriter(transport, protocol, reader, loop)
    return reader, writer


class JsonLink:
    """Keeps a JSON-lines connection up and hands every received object to `on_line`."""

    def __init__(self, name: str, path: str, on_line: OnLine,
                 on_up: Optional[Callable[[], None]] = None,
                 on_down: Optional[Callable[[], None]] = None,
                 text_commands: bool = False):
        self.name, self.path = name, path
        self.on_line, self.on_up, self.on_down = on_line, on_up, on_down
        self._writer: Optional[asyncio.StreamWriter] = None
        self.text_commands = text_commands

    @property
    def up(self) -> bool:
        return self._writer is not None

    def send(self, obj: dict) -> bool:
        if self._writer is None:
            log.debug("%s down, dropped %s", self.name, obj)
            return False
        self._writer.write((json.dumps(obj, separators=(",", ":")) + "\n").encode())
        return True

    async def run(self) -> None:
        while True:
            try:
                reader, writer = await open_path(self.path)
            except OSError as e:
                log.debug("%s: %s", self.name, e)
                await asyncio.sleep(1)
                continue
            log.info("%s connected (%s)", self.name, self.path)
            self._writer = writer
            if self.on_up:
                self.on_up()
            try:
                while line := await reader.readline():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        log.warning("%s: bad line %r", self.name, line[:120])
                        continue
                    if isinstance(obj, dict):
                        r = self.on_line(obj)
                        if asyncio.iscoroutine(r):
                            await r
            except (OSError, asyncio.IncompleteReadError) as e:
                log.info("%s: %s", self.name, e)
            finally:
                self._writer = None
                try:
                    writer.close()
                except Exception:
                    pass
                log.info("%s disconnected", self.name)
                if self.on_down:
                    self.on_down()
            await asyncio.sleep(1)
