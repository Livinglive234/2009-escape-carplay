"""Stand-in for the desktop session in the sim: runs until `logout` is written to
RUN_DIR/desktop.in (the fakes' `desktop logout`), or until glue stops it (the car moving off).

    python3 -m glue.fakes.desktop RUN_DIR
"""

import os
import sys


def main(run_dir: str) -> None:
    fifo = os.path.join(run_dir, "desktop.in")
    try:
        os.mkfifo(fifo)
    except FileExistsError:
        pass
    print("[desktop] session started; `desktop logout` in the fakes ends it", flush=True)
    while True:
        with open(fifo) as f:              # blocks until a writer opens it
            for line in f:
                if line.strip() == "logout":
                    print("[desktop] logged out", flush=True)
                    return


if __name__ == "__main__":
    main(sys.argv[1])
