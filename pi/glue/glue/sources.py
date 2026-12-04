"""Getting the radio onto a source: the gateway's direct select if it has one, else Media
presses through the interposer until MS-CAN reports the source."""

from __future__ import annotations

import asyncio
import logging
from typing import Callable, Optional

log = logging.getLogger(__name__)


class SourceSelector:
    def __init__(self, press_media: Callable[[], None],
                 direct: Callable[[str], bool],
                 on_fail: Optional[Callable[[str], None]] = None,
                 max_presses: int = 8, step_timeout: float = 2.0):
        self.press_media, self.direct, self.on_fail = press_media, direct, on_fail
        self.max_presses, self.step_timeout = max_presses, step_timeout
        self.current: Optional[str] = None
        self._changed = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._press_pending = False       # a Media press whose source change hasn't arrived

    def source_changed(self, source: str) -> None:
        self.current = source
        self._press_pending = False
        self._changed.set()

    def select(self, target: str) -> None:
        if self._task and not self._task.done():
            self._task.cancel()           # a newer request wins
        self._task = asyncio.get_running_loop().create_task(self._go(target))

    def cancel(self) -> None:
        """Stop pressing Media (e.g. at key-off). A press already sent still lands."""
        if self._task and not self._task.done():
            self._task.cancel()

    async def _wait_change(self) -> bool:
        try:
            await asyncio.wait_for(self._changed.wait(), self.step_timeout)
            return True
        except asyncio.TimeoutError:
            self._press_pending = False
            return False

    async def _go(self, target: str) -> None:
        if self._press_pending:
            # An earlier request's press is still on its way: let it land before counting,
            # or the radio overshoots by one.
            self._changed.clear()
            await self._wait_change()
        if self.current == target:
            return
        self._changed.clear()
        if self.direct(target):
            log.info("source %s: direct select", target)
            await self._wait_change()
            if self.current == target:
                return
            log.warning("source %s: direct select not confirmed, using Media presses", target)
        for i in range(self.max_presses):
            self._changed.clear()
            self._press_pending = True
            self.press_media()
            if not await self._wait_change():
                log.warning("source %s: no change after Media press %d", target, i + 1)
                continue
            if self.current == target:
                log.info("source %s after %d Media press(es)", target, i + 1)
                return
        log.error("source %s: not reached after %d presses", target, self.max_presses)
        if self.on_fail:
            self.on_fail(target)
