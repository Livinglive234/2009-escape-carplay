# Pi system image

Raspberry Pi OS Lite (64-bit) plus EscaPi. Two ways to get there; both use the same scripts.

## On a running Pi (bench development)

1. Flash Raspberry Pi OS Lite (64-bit) with Raspberry Pi Imager: user `escapi`, SSH on.
2. On the Pi:
   ```
   git clone https://github.com/Livinglive234/2009-escape-carplay.git ~/escapi && cd ~/escapi
   sudo apt install $(grep -v '^#' pi/image/packages.txt)
   sudo pi/image/install.sh /
   sudo pi/image/build-components.sh
   sudo pi/image/setup-data.sh /dev/nvme0n1 2048    # or the SD card; see the script's notes
   sudo reboot
   ```
3. Once it all works: `sudo raspi-config nonint do_overlayfs 0` for the read-only root.

`install.sh` is safe to run again after a `git pull` (glue and the config files are replaced).

## As an image (pi-gen)

`pi-gen/` is a custom stage for [pi-gen](https://github.com/RPi-Distro/pi-gen) (arm64 branch):
stages 0-2 (Lite), then `stage-escapi` installs the packages, runs `install.sh`, builds the
native parts in the image and turns on the read-only root. See `pi-gen/config` for the command.
Building the native parts under emulation is slow (an hour or more); building on a Pi is minutes.

## What goes where

| Path | What |
|---|---|
| `/opt/escapi/glue` | glue (Python) |
| `/opt/escapi/{shell,fastcarplay,ipod}` | built by `build-components.sh` |
| `/etc/escapi/` | `glue.json` (with the version), `fastcarplay-settings.txt` |
| `~escapi/.config/systemd/user/` | `escapi-session.target`: glue, shell, FastCarPlay |
| `/etc/systemd/system/escapi-ipod.service` | iPod client, started by udev with `/dev/iap0` |
| `~escapi/.config/labwc/` | `rc.xml`, `autostart` (starts the session target) |
| `~escapi/.config/wireplumber/` | audio to the emulated iPod, the USB mic as input |
| `/etc/udev/rules.d/` | `/dev/io-node`, `/dev/can-gw`, `/dev/iap0`, USB stick mount |
| `/etc/tmpfiles.d/escapi.conf` | `/run/glue`, `/run/fastcarplay`, `/data/glue`, `/data/logs` |
| `/boot/firmware/config.txt` | the fragment in `pi/system/config.txt.fragment` |
| `/etc/systemd/network/` | `can0` (USB-CAN on the OBD port) at 500 kbit/s |
| `/data` | the writable partition `ESCAPI-DATA` (phones, settings, logs) |

Start-up: tty1 autologin → `labwc` → its autostart starts `escapi-session.target` → glue, the
shell and FastCarPlay.

## Not done yet

- **ipod-gadget** (kernel module): needs porting to the current Pi kernel; build and load it
  by hand until then, and add DKMS packaging once it builds.
- **Panel output mode** in `config.txt` (DPI timings or an HDMI mode), once the panel is known.
- **TC358743 capture overlay**, once the capture chain is built.
- **Pi 5 EEPROM:** `POWER_OFF_ON_HALT=1` (`sudo rpi-eeprom-config --edit`), not scripted.
- **Boot time:** measure power to `READY` and trim services (plan §13).
- **Updates** from a USB stick (signed bundle) and ESP32 flashing with esptool.
- None of this has run on a Pi yet: expect fixes on the first install.
