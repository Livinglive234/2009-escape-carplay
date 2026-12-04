"""Phone policy (plan §10): the Pi keeps the priority list and tells the dongle whom to connect.

`PhonePolicy` is pure: it takes FastCarPlay's control-socket events, the shell's phone actions
and the clock, and returns FastCarPlay commands as (cmd, fields) tuples. `PhoneStore` keeps the
list on /data.

FastCarPlay runs with `autoconnect = false`, so the dongle connects nobody on its own:
- on start, dongle online and after a disconnect: ask `inrange`, then `connect` the
  highest-priority phone that is in range and has autoconnect on; on `device-not-found`,
  `connect-failed` or a timeout, try the next one;
- a phone the user taps connects even with autoconnect off;
- a phone with autoconnect off that connects without being asked is disconnected;
- a wired phone is the user's choice: the policy leaves it alone.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger(__name__)

CONNECT_TIMEOUT = 20.0      # s from `connect` to a phone, before trying the next one
INRANGE_TIMEOUT = 5.0       # s to wait for the `inrange` answer
FAIL_CODES = ("device-not-found", "connect-failed")


@dataclass
class Phone:
    address: str
    name: str = ""
    autoconnect: bool = True
    kind: str = ""              # carplay | android-auto, learnt when it last connected


@dataclass
class PhonePolicy:
    phones: list = field(default_factory=list)      # Phone, highest priority first
    inrange: set = field(default_factory=set)
    dongle: bool = False
    connected: Optional[str] = None                 # name, as the dongle reports it
    connected_wired: bool = False
    connected_kind: str = ""                       # carplay | android-auto
    held: bool = False                              # user pressed Disconnect: no autoconnect
    trying: list = field(default_factory=list)      # addresses left to try, in order
    attempt: Optional[str] = None                   # address being connected
    deadline: Optional[float] = None
    user_choice: Optional[str] = None               # address the user tapped
    waiting_inrange: bool = False
    changed: bool = False                           # store needs saving

    # -- queries --

    def find(self, address: str) -> Optional[Phone]:
        return next((p for p in self.phones if p.address == address), None)

    def connected_address(self) -> Optional[str]:
        if self.connected is None:
            return None
        if self.attempt and self.find(self.attempt):
            return self.attempt
        match = [p.address for p in self.phones if p.name == self.connected]
        return match[0] if len(match) == 1 else None

    def snapshot(self) -> dict:
        """What the shell's Phones page shows."""
        current = self.connected_address()
        return {
            "dongle": self.dongle,
            "connected": self.connected,
            "wired": self.connected_wired,
            "kind": self.connected_kind if self.connected is not None else "",
            "connecting": self.attempt if self.connected is None else None,
            "phones": [{"address": p.address, "name": p.name, "autoconnect": p.autoconnect,
                        "kind": p.kind,
                        "inrange": p.address in self.inrange,
                        "connected": p.address == current} for p in self.phones],
        }

    # -- FastCarPlay events --

    def on_event(self, msg: dict, now: float) -> list:
        ev = msg.get("event")
        out: list = []
        if ev == "paired":
            self._merge_paired(msg.get("phones", []))
        elif ev == "inrange":
            self.inrange = set(msg.get("addresses", []))
            if self.waiting_inrange:
                self.waiting_inrange = False
                self._start_trying(now, out)
        elif ev == "dongle":
            self.dongle = bool(msg.get("online"))
            if self.dongle:
                out.append(("list", {}))
                self._search(now, out)
            else:
                self._lost()
        elif ev == "status":
            was = self.dongle
            self.dongle = bool(msg.get("dongle", self.dongle))
            if msg.get("phone"):
                self._phone_up(msg, out)
            elif self.connected is not None:
                self._dropped(now, out)
            elif self.dongle and not was:
                self._search(now, out)
        elif ev == "phone" and msg.get("connected") is False:
            if self.connected is not None:
                self._dropped(now, out)
        elif ev == "control" and msg.get("name") in FAIL_CODES and self.attempt:
            self._next(now, out)
        return out

    def start(self, now: float) -> list:
        """FastCarPlay's socket came up."""
        out: list = [("status", {}), ("list", {})]
        return out

    def tick(self, now: float) -> list:
        out: list = []
        if self.deadline is not None and now >= self.deadline and self.connected is None:
            if self.waiting_inrange:
                self.waiting_inrange = False        # no answer: try everyone in order
                self.inrange = {p.address for p in self.phones}
                self._start_trying(now, out)
            elif self.attempt:
                self._next(now, out)
        return out

    # -- shell actions --

    def on_action(self, msg: dict, now: float) -> list:
        action, address = msg.get("action"), msg.get("address")
        out: list = []
        phone = self.find(address) if address else None
        if action == "connect" and address:
            if self.connected_address() == address:
                return out
            self.user_choice = address
            self.held = False
            self.trying = []
            self._connect(address, now, out)
        elif action == "forget" and address:
            if phone:
                self.phones.remove(phone)
                self.changed = True
            out.append(("forget", {"address": address}))
        elif action == "autoconnect" and phone:
            phone.autoconnect = bool(msg.get("on"))
            self.changed = True
        elif action == "move" and phone:
            to = max(0, min(int(msg.get("to", 0)), len(self.phones) - 1))
            self.phones.remove(phone)
            self.phones.insert(to, phone)
            self.changed = True
        elif action == "disconnect":
            self.trying, self.attempt, self.deadline = [], None, None
            self.held = True             # stay disconnected until the user connects or searches
            out.append(("disconnect", {}))
        elif action == "pair":
            out.append(("pair", {}))
        elif action == "inrange":
            out.append(("inrange", {}))            # refresh the page's in-range marks
        elif action == "search":
            self.held = False
            self._search(now, out)
        else:
            log.warning("unknown phone action %s", msg)
        return out

    # -- internals --

    def _merge_paired(self, paired: list) -> None:
        """The dongle's list is the truth for who is paired; ours keeps the order and flags."""
        addrs = [p.get("address") for p in paired if p.get("address")]
        kept = [p for p in self.phones if p.address in addrs]
        for entry in paired:
            a = entry.get("address")
            if not a:
                continue
            mine = next((p for p in kept if p.address == a), None)
            if mine is None:
                kept.append(Phone(a, entry.get("name", ""), True))     # new phones go last
            elif entry.get("name") and mine.name != entry["name"]:
                mine.name = entry["name"]
        if [vars(p) for p in kept] != [vars(p) for p in self.phones]:
            self.phones = kept
            self.changed = True

    def _search(self, now: float, out: list) -> None:
        if not self.dongle or self.connected is not None or self.held:
            return
        self.waiting_inrange = True
        self.deadline = now + INRANGE_TIMEOUT
        out.append(("inrange", {}))

    def _start_trying(self, now: float, out: list) -> None:
        self.trying = [p.address for p in self.phones if p.autoconnect and p.address in self.inrange]
        self.attempt, self.deadline = None, None
        self._next(now, out)

    def _next(self, now: float, out: list) -> None:
        self.attempt, self.deadline = None, None
        if self.user_choice:
            self.user_choice = None                  # the tapped phone didn't come: back to the list
            self.trying = [p.address for p in self.phones
                           if p.autoconnect and p.address in self.inrange]
        if self.trying:
            self._connect(self.trying.pop(0), now, out)

    def _connect(self, address: str, now: float, out: list) -> None:
        self.attempt = address
        self.deadline = now + CONNECT_TIMEOUT
        out.append(("connect", {"address": address}))

    def _phone_up(self, msg: dict, out: list) -> None:
        first = self.connected is None
        self.connected = msg.get("name") or self.connected or ""
        self.connected_wired = msg.get("wifi", 1) == 0
        if msg.get("method"):
            self.connected_kind = ("android-auto" if "android" in str(msg["method"]).lower()
                                   else "carplay")
        elif first:
            self.connected_kind = "carplay"
        if msg.get("method"):
            address = self.connected_address()
            phone = self.find(address) if address else None
            if phone and phone.kind != self.connected_kind:
                phone.kind = self.connected_kind
                self.changed = True
        if not first:
            return
        self.deadline = None
        self.trying = []
        if self.connected_wired:
            self.attempt = self.user_choice = None
            return
        address = self.connected_address()
        phone = self.find(address) if address else None
        asked = address is not None and address in (self.attempt, self.user_choice)
        if phone and not phone.autoconnect and not asked:
            out.append(("disconnect", {}))
        self.user_choice = None

    def _dropped(self, now: float, out: list) -> None:
        """The phone went away. If it went because the user tapped another phone, wait for
        that one; otherwise look for the best phone in range."""
        choice = self.user_choice
        self._lost()
        if choice:
            self.user_choice = self.attempt = choice
            self.deadline = now + CONNECT_TIMEOUT
        else:
            self._search(now, out)

    def _lost(self) -> None:
        self.connected = None
        self.connected_wired = False
        self.connected_kind = ""
        self.attempt = self.deadline = None
        self.trying = []
        self.waiting_inrange = False


class PhoneStore:
    """The phone list as JSON on /data, written atomically."""

    def __init__(self, path: str):
        self.path = path

    def load(self) -> list:
        try:
            with open(self.path) as f:
                data = json.load(f)
            return [Phone(p["address"], p.get("name", ""), bool(p.get("autoconnect", True)),
                          p.get("kind", ""))
                    for p in data.get("phones", []) if p.get("address")]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.error("phone store %s unreadable (%s); starting empty", self.path, e)
            return []

    def save(self, phones: list) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"phones": [vars(p) for p in phones]}, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
