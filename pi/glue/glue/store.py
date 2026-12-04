"""Small JSON files on /data, written atomically (a power cut leaves the old or the new file)."""

from __future__ import annotations

import json
import logging
import os

log = logging.getLogger(__name__)


def load_json(path: str, default):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as e:
        log.error("%s unreadable (%s); using defaults", path, e)
        return default


def save_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
