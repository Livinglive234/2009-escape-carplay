#!/bin/bash
# Build the shell, FastCarPlay, the iPod client and ipod-gadget, and install them in /opt/escapi.
# Runs on the Pi (or in the pi-gen chroot, slowly, under emulation). Needs packages.txt.
#   sudo pi/image/build-components.sh [WORKDIR]
set -euo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
WORK=${1:-/var/tmp/escapi-build}
mkdir -p "$WORK" /opt/escapi/{shell,fastcarplay,ipod}

fetch() {   # fetch URL DIR [REF]
    if [ -d "$2/.git" ]; then git -C "$2" fetch -q && git -C "$2" checkout -q "${3:-origin/HEAD}"
    else git clone -q "$1" "$2" && { [ -z "${3:-}" ] || git -C "$2" checkout -q "$3"; }; fi
}

# Shell (in this repo)
cmake -S "$REPO/pi/shell" -B "$WORK/shell" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$WORK/shell"
install -m 755 "$WORK/shell/shell" /opt/escapi/shell/shell

# FastCarPlay (our fork)
fetch https://github.com/Livinglive234/FastCarPlay.git "$WORK/FastCarPlay" origin/main
make -C "$WORK/FastCarPlay" release
install -m 755 "$WORK/FastCarPlay/out/app" /opt/escapi/fastcarplay/fastcarplay

# iPod client (our fork)
fetch https://github.com/Livinglive234/ipod.git "$WORK/ipod" origin/master
(cd "$WORK/ipod" && go build -o /opt/escapi/ipod/ipod ./cmd/ipod)

# ipod-gadget kernel module, through DKMS so kernel updates rebuild it.
# TODO: written for Linux 4.x; expect patches for the Pi's current kernel (plan §7).
fetch https://github.com/oandrew/ipod-gadget.git "$WORK/ipod-gadget"
echo "ipod-gadget: build and load by hand for now (see pi/image/README.md)"

# Tabby (terminal for the desktop): not in Debian, so its official arm64 .deb from GitHub,
# pinned to a version (bump TABBY_VERSION to update).
TABBY_VERSION=${TABBY_VERSION:-1.0.238}
deb="$WORK/tabby-$TABBY_VERSION-linux-arm64.deb"
[ -f "$deb" ] || curl -fL -o "$deb" \
    "https://github.com/Eugeny/tabby/releases/download/v$TABBY_VERSION/tabby-$TABBY_VERSION-linux-arm64.deb"
apt-get install -y "$deb"

# The IEEE OUI list for the wireless radar's maker names (plan §3): "AABBCC<tab>Vendor" lines
# (MA-L: 6 hex digits, MA-M: 7, MA-S: 9; smaller makers such as Leonardo's units are in the last two)
curl -fL -o "$WORK/oui.csv" https://standards-oui.ieee.org/oui/oui.csv
curl -fL -o "$WORK/mam.csv" https://standards-oui.ieee.org/oui28/mam.csv
curl -fL -o "$WORK/oui36.csv" https://standards-oui.ieee.org/oui36/oui36.csv
python3 - /opt/escapi/oui.tsv "$WORK/oui.csv" "$WORK/mam.csv" "$WORK/oui36.csv" <<'PY'
import csv, sys
with open(sys.argv[1], "w") as out:
    for path in sys.argv[2:]:
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                p, name = row.get("Assignment", "").strip().upper(), row.get("Organization Name", "").strip()
                if len(p) in (6, 7, 9) and name:
                    out.write(f"{p}\t{name}\n")
PY

echo "Built into /opt/escapi"
