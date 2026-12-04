"""Drive the state machine by hand, with no hardware.

Reads one event per line on stdin and prints the commands that come out, plus the new state.
Each line is an event name and optional JSON fields, for example:

    PiReady
    FordBootDone {"now": 10}
    PhoneConnected {"name": "iPhone"}
    SourceChanged {"source": "fm"}
    AudioEvent {"kind": "call", "start": true}

Run:  python3 -m glue.sim
"""

import json
import sys
from dataclasses import asdict

from . import state


def main() -> None:
    brain = state.Brain()
    for line in sys.stdin:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, args = line.partition(" ")
        cls = getattr(state, name, None)
        if cls is None:
            print(f"? unknown event {name}")
            continue
        try:
            ev = cls(**(json.loads(args) if args else {}))
        except (TypeError, json.JSONDecodeError) as e:
            print(f"? {e}")
            continue
        for cmd in brain.handle(ev):
            print("  ->", type(cmd).__name__, json.dumps(asdict(cmd)) if asdict(cmd) else "")
        print(f"  [display={brain.display} page={brain.page} source={brain.source} "
              f"cut_ins={sorted(brain.cut_ins)} usb={brain.usb} power={brain.power}]")


if __name__ == "__main__":
    main()
