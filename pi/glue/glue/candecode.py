"""MS-CAN frames -> car values. EMPTY until the logs (plan §11, §14): each entry is an ID and a
function from the 8 data bytes to a `Vehicle.update` dict. Fill in from SavvyCAN sessions:
doors (open each one in turn), speed (drive at known speeds), locks, RAP / ACM state, volume.
"""

from __future__ import annotations

from typing import Callable, Optional

Decoder = Callable[[bytes], Optional[dict]]

# id -> decoder. Example shape, NOT real Ford IDs:
#   0x3B5: lambda d: {"doors": [n for n, bit in (("fl", 0), ("fr", 1)) if d[0] >> bit & 1]},
DECODERS: dict[int, Decoder] = {}


def decode(can_id: int, data: bytes) -> Optional[dict]:
    fn = DECODERS.get(can_id)
    if fn is None:
        return None
    try:
        return fn(data)
    except (IndexError, ValueError):
        return None
