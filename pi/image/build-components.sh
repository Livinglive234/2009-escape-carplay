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

# CHIRP (ham radio programming, on the desktop): not packaged in Debian any more, and its
# download site blocks scripts, so from its GitHub source at a pinned commit, into its own
# venv with the system's wxPython (python3-wxgtk4.0). Bump CHIRP_COMMIT to update.
CHIRP_COMMIT=${CHIRP_COMMIT:-6d04bd6e67feb454bb1d8abeaa780889a6aed8dd}
python3 -m venv --system-site-packages /opt/escapi/chirp
/opt/escapi/chirp/bin/pip install -q "chirp @ git+https://github.com/kk7ds/chirp@$CHIRP_COMMIT"
ln -sf /opt/escapi/chirp/bin/chirp /usr/local/bin/chirp
# its launcher entry and icon, so the panel's taskbar can draw CHIRP's icon (it looks them up by window class)
CHIRP_SHARE=$(/opt/escapi/chirp/bin/python3 -c "import chirp, os; print(os.path.join(os.path.dirname(chirp.__file__), \"share\"))")
install -Dm644 "$CHIRP_SHARE/chirp.desktop" /usr/share/applications/chirp.desktop
install -Dm644 "$CHIRP_SHARE/chirp.png" /usr/share/icons/hicolor/256x256/apps/chirp.png
install -Dm644 "$CHIRP_SHARE/chirp.svg" /usr/share/icons/hicolor/scalable/apps/chirp.svg
# radios' programming cables are USB serial: the user needs the dialout group (the nodes too)
usermod -aG dialout escapi 2>/dev/null || echo "add the escapi user to dialout by hand"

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

# Claude Code (a terminal on the desktop runs it): Anthropic's official npm package, global in
# /usr/local; `npm update -g @anthropic-ai/claude-code` (or its own `claude update`) updates it.
# git and gh (GitHub's CLI) come from Debian; sign in with `gh auth login` on the desktop.
npm install -g @anthropic-ai/claude-code

# Tailscale: Tailscale's own apt repository (so it updates with apt like everything else).
# The root is read-only, so its login state lives on /data; sign in once with `sudo tailscale up`.
curl -fsSL https://pkgs.tailscale.com/stable/debian/bookworm.noarmor.gpg \
    -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL https://pkgs.tailscale.com/stable/debian/bookworm.tailscale-keyring.list \
    -o /etc/apt/sources.list.d/tailscale.list
apt-get update -q && apt-get install -y tailscale
echo 'FLAGS="--state=/data/tailscale/tailscaled.state"' > /etc/default/tailscaled
mkdir -p /etc/systemd/system/tailscaled.service.d
printf '[Service]\nExecStartPre=/bin/mkdir -p /data/tailscale\n' > /etc/systemd/system/tailscaled.service.d/data.conf
systemctl enable tailscaled 2>/dev/null || true


echo "Built into /opt/escapi"
