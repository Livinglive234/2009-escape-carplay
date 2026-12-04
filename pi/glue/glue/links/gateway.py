"""Top-display gateway (ESP32-C6) over USB serial. See docs/plan.md §12."""

from __future__ import annotations

import logging

from .jsonlines import JsonLink

log = logging.getLogger(__name__)


class Gateway:
    def __init__(self, path: str):
        self.link = JsonLink("gateway", path, self._on_line)
        self.forwarding = False
        self.direct_source_select = False   # set from the gateway's status once it's decoded

    async def run(self) -> None:
        await self.link.run()

    def _on_line(self, msg: dict) -> None:
        if msg.get("t") == "status":
            self.forwarding = bool(msg.get("forwarding"))
            self.direct_source_select = bool(msg.get("source-select"))

    def top(self, lines: list[str], priority: int = 0, timeout: float = 5.0) -> None:
        self.link.send({"t": "top", "lines": lines, "priority": priority, "timeout": timeout})

    def release_top(self) -> None:
        self.link.send({"t": "top-release"})

    def select_source(self, source: str) -> bool:
        if not (self.link.up and self.direct_source_select):
            return False
        return self.link.send({"t": "source", "source": source})
