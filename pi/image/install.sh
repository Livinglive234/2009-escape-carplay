#!/bin/bash
# Put EscaPi's files into a Raspberry Pi OS root file system.
#   sudo pi/image/install.sh /            on a running Pi (bench development)
#   install.sh "$ROOTFS_DIR"              from the pi-gen stage
# Installs glue and the system files only; build-components.sh builds the shell, FastCarPlay,
# the iPod client and ipod-gadget (on the Pi, or in the pi-gen chroot).
set -euo pipefail

ROOT=${1:?usage: install.sh ROOTFS}
REPO=$(cd "$(dirname "$0")/../.." && pwd)
SYS=$REPO/pi/system
USER_NAME=escapi
VERSION=$(git -C "$REPO" describe --always --dirty 2>/dev/null || echo dev)

inst() { install -D -m "${3:-644}" "$1" "$ROOT$2"; }

# glue (pure Python, no build)
rm -rf "$ROOT/opt/escapi/glue"
mkdir -p "$ROOT/opt/escapi/glue"
cp -r "$REPO/pi/glue/glue" "$ROOT/opt/escapi/glue/"
find "$ROOT/opt/escapi/glue" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$ROOT/opt/escapi/glue/glue/fakes" "$ROOT/opt/escapi/glue/glue/sim.py"   # laptop-only

# configuration
python3 - "$SYS/glue.json" "$ROOT/etc/escapi/glue.json" "$VERSION" <<'PY'
import json, os, sys
cfg = json.load(open(sys.argv[1])); cfg["version"] = sys.argv[3]
os.makedirs(os.path.dirname(sys.argv[2]), exist_ok=True)
json.dump(cfg, open(sys.argv[2], "w"), indent=1)
PY
inst "$SYS/fastcarplay-settings.txt" /etc/escapi/fastcarplay-settings.txt

# systemd: user session units for the escapi user, system unit for the iPod client
for u in escapi-session.target escapi-glue.service escapi-shell.service fastcarplay.service; do
    inst "$SYS/systemd/$u" "/home/$USER_NAME/.config/systemd/user/$u"
done
inst "$SYS/systemd/escapi-ipod.service" /etc/systemd/system/escapi-ipod.service
inst "$SYS/tmpfiles-escapi.conf" /etc/tmpfiles.d/escapi.conf
inst "$SYS/autologin/autologin.conf" /etc/systemd/system/getty@tty1.service.d/autologin.conf
inst "$SYS/autologin/profile-labwc.sh" /etc/profile.d/escapi-labwc.sh
inst "$SYS/sudoers-escapi" /etc/sudoers.d/escapi 440
inst "$SYS/bin/escapi-readonly" /usr/local/bin/escapi-readonly 755

# compositor, audio, udev
inst "$SYS/labwc/rc.xml" "/home/$USER_NAME/.config/labwc/rc.xml"
inst "$SYS/labwc/autostart" "/home/$USER_NAME/.config/labwc/autostart" 755
# the desktop session (plan §3): a nested labwc's config, read with `labwc -C`
for f in rc.xml menu.xml autostart waybar.jsonc waybar.css kdeglobals themerc-override \
         tabby-config.yaml kwalletrc mimeapps.list environment gtk-settings.ini; do
    inst "$SYS/desktop/$f" "/etc/escapi/desktop/$f"
done
# Quiet radios (plan §3): the Pi's Wi-Fi radio off at every boot (glue turns it on only for
# Scan or a join), random MAC for scans; the Pi's Bluetooth off, BlueZ not started
inst "$SYS/networkmanager/90-escapi-quiet.conf" /etc/NetworkManager/conf.d/90-escapi-quiet.conf
inst "$SYS/networkmanager/NetworkManager.state" /var/lib/NetworkManager/NetworkManager.state
inst "$SYS/bin/escapi-wifi-setup" /usr/local/bin/escapi-wifi-setup 755
inst "$SYS/systemd/escapi-bluetooth-off.service" /etc/systemd/system/escapi-bluetooth-off.service
if [ -d "$ROOT/etc/systemd/system" ]; then
    mkdir -p "$ROOT/etc/systemd/system/multi-user.target.wants"
    ln -sf /etc/systemd/system/escapi-bluetooth-off.service \
        "$ROOT/etc/systemd/system/multi-user.target.wants/escapi-bluetooth-off.service"
    rm -f "$ROOT/etc/systemd/system/bluetooth.target.wants/bluetooth.service" \
          "$ROOT/etc/systemd/system/dbus-org.bluez.service"     # BlueZ off until wanted
fi
# wireless radar (plan §3): the watch list, copied once to /data (edited there)
inst "$SYS/radar/watch.json" /etc/escapi/radar/watch.json
# Firefox's first run: no welcome or terms screen, no telemetry, studies or default-browser
# nagging (system policies; both paths Firefox builds on Debian / Raspberry Pi OS read)
inst "$SYS/desktop/firefox-policies.json" /etc/firefox/policies/policies.json
inst "$SYS/desktop/firefox-policies.json" /usr/lib/firefox/distribution/policies.json
inst "$SYS/wireplumber/51-escapi.conf" \
     "/home/$USER_NAME/.config/wireplumber/wireplumber.conf.d/51-escapi.conf"
inst "$SYS/network/80-escapi-can0.network" /etc/systemd/network/80-escapi-can0.network
if [ -d "$ROOT/etc/systemd/system" ]; then        # systemd-networkd brings can0 up at boot
    mkdir -p "$ROOT/etc/systemd/system/multi-user.target.wants"
    ln -sf /lib/systemd/system/systemd-networkd.service \
        "$ROOT/etc/systemd/system/multi-user.target.wants/systemd-networkd.service"
fi
for r in "$SYS"/udev/*.rules; do
    inst "$r" "/etc/udev/rules.d/$(basename "$r")"
done

# /data and the boot config (each appended once)
mkdir -p "$ROOT/data"
grep -q ESCAPI-DATA "$ROOT/etc/fstab" 2>/dev/null || cat "$SYS/fstab-data" >> "$ROOT/etc/fstab"
CFG="$ROOT/boot/firmware/config.txt"
if [ -f "$CFG" ] && ! grep -q "EscaPi" "$CFG"; then
    { echo; echo "# --- EscaPi ---"; cat "$SYS/config.txt.fragment"; } >> "$CFG"
fi

# ownership of the user's files (the user exists inside the target root)
if chroot "$ROOT" id -u "$USER_NAME" >/dev/null 2>&1; then
    chroot "$ROOT" chown -R "$USER_NAME:$USER_NAME" "/home/$USER_NAME/.config"
fi
echo "EscaPi files installed in $ROOT ($VERSION)"
