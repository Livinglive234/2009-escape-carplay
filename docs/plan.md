# System design

The full design for adding CarPlay / Android Auto and custom screens to the factory nav radio,
by subsystem. Pin references are from [connectors.md](connectors.md), parts are in
[shopping-list.md](shopping-list.md), and the build order is in
[build-checklist.md](build-checklist.md). Options that were considered and set aside are in
[alternatives.md](alternatives.md).

Contents:
1. [Ground rules](#1-ground-rules)
2. [Overview](#2-overview)
3. [Raspberry Pi and software](#3-raspberry-pi-and-software)
4. [I/O node (ESP32-S3)](#4-io-node-esp32-s3)
5. [Video](#5-video)
6. [Touch](#6-touch)
7. [Audio](#7-audio)
8. [Steering-wheel buttons and the interposer harness](#8-steering-wheel-buttons-and-the-interposer-harness)
9. [Console USB router](#9-console-usb-router)
10. [Phone management](#10-phone-management)
11. [CAN logging](#11-can-logging)
12. [Top display](#12-top-display)
13. [Power and install](#13-power-and-install)
14. [Car data: gauges, Car screen, doors, locks, parking aid](#14-car-data-gauges-car-screen-doors-locks-parking-aid)
15. [Open questions](#15-open-questions)

---

## 1. Ground rules

- **Factory by default.** The video mux, touch switch, USB router and button interposer all
  default to stock when unpowered. The panel, touch, console port and wheel buttons work
  exactly as from the factory whenever the added system is off, booting or crashed.
- **Watchdog.** The Pi sends a heartbeat to the I/O node. If it stops for about a second, the
  I/O node puts everything back to stock.
- **Held by a live signal.** Every bypass relay and switch select that leaves stock (the
  interposer's bypass relay, the gateway's relay, the video, touch and USB selects) is held
  by firmware that's running, not by a pin left high. The ESP32 toggles one pin (~1 kHz) into a
  small charge pump; its output is an "alive" line that every relay coil and every non-stock
  select is gated by (AND gate or the switch IC's enable). If the ESP32 freezes with any pin
  stuck high or low, the alive line falls and everything drops to stock within a fraction of a
  second. The ESP32's own hardware
  watchdog resets it on a hang, which also returns every pin to its stock default.
- **CAN.** MS-CAN transmit is fine where a feature needs it (the top-display gateway, and the I/O node
  if a feature needs it). Each transmitting node has a hardware fallback (bypass relay or TX cut) to
  stock. Nothing transmits on HS-CAN (powertrain), except standard OBD and Ford diagnostic
  requests through the OBD port by a dedicated adapter, rate-limited (§14).
- **No cut factory wires.** Everything connects through a plug-in interposer harness or the
  existing console USB cable, so removing it returns the car to stock.
- **Safety.** Nothing touches the hybrid high-voltage system. Never tap wiring at the steering
  wheel or clockspring (airbag circuits).

---

## 2. Overview

The block diagram is in the [README](../README.md#architecture).

The Pi is a second head unit. The panel shows either the factory picture or the Pi's output;
the Pi switches between its own pages (CarPlay, your screens, settings) internally. On SYNC
screens the Pi shows the captured factory picture with one extra button added (the
software's name, styled like any other SYNC button), and tapping it opens the Pi's screens.

---

## 3. Raspberry Pi and software

### Board: Raspberry Pi 5, 4 GB

- **Headroom.** The CarPlay client is native C++ and light, so most of the CPU is free for your
  own UI, the SYNC link, logging and later projects.
- **H.264.** The Pi 5 has no hardware H.264 decoder (only HEVC), but software-decodes
  CarPlay's stream at a small panel's resolution easily.
- **Power button and low-power halt**, used by the I/O node's power control (see
  [Power and install](#13-power-and-install)).
- **USB device mode on USB-C**, needed for the emulated iPod (see [Audio](#7-audio)).
- **Built-in RTC** (battery connector), **NVMe over PCIe** (boot from an SSD instead of SD), and
  **DPI output** from GPIO if the panel turns out to be parallel RGB.
- **4 GB is the right size.** 8 GB isn't needed with a native client.

| Load on the Pi 5 | |
|---|---|
| FastCarPlay + H.264 software decode at panel resolution | Light to moderate (the biggest load) |
| Factory video capture + compositing | Light (zero-copy display planes) |
| Your own UI pages | Light to moderate |
| iPod emulation, serial links, CAN decoding, logging | Very light |

The one heavy kind of side project would be video *recording*: there's no hardware H.264
encoder.

### USB ports

The Pi 5 has 4 USB-A ports plus USB-C (the iPod link to SYNC). The system needs four USB-A (more later)
devices, so a **powered USB hub** is part of the core build:

1. Carlinkit dongle
2. USB mic
3. I/O node (ESP32-S3)
4. Console USB router, Pi path (USB sticks, keyboard)
5. Later: rear camera capture stick and the cluster node (see [future.md](future.md))

Put the low-bandwidth devices (mic, the ESP32s, the console path) on the hub and keep the
Carlinkit on a Pi port.

### Software

**CarPlay client: FastCarPlay**, from our fork
([Livinglive234/FastCarPlay](https://github.com/Livinglive234/FastCarPlay), `main` branch).
Upstream is [niellun/FastCarPlay](https://github.com/niellun/FastCarPlay) (C++, SDL2, FFmpeg,
libusb, GPL-3.0).
- Light: runs on a Pi Zero 2 W and starts in about a second.
- Supports the USB encryption that newer dongle firmware can use (`encryption` in
  `settings.txt`).
- `on-connect-script` / `on-disconnect-script`, and a key pipe that takes single bytes
  (1–255) mapped to CarPlay keys.
- Mic support (Siri, calls). Navigation prompts over music need **PipeWire** (or PulseAudio);
  plain ALSA drops the second channel.
- Set `width` / `height` to the panel's native resolution once it's known (no scaling), and
  keep `source-fps = 60`.
- Multi-touch isn't supported, which doesn't matter: a 4-wire resistive panel only senses one
  point. Maps' pinch-zoom is replaced by its +/− buttons.

Changes on our fork:
- Don't re-set the dongle's USB configuration when it's already active, and find the dongle
  automatically by vendor and known product IDs (both from mbt28/FastCarPlay).
- A **control socket** for phone management (see [Phone management](#10-phone-management)).
- **Lower-latency software decode** (the Pi 5 has no H.264 hardware): low-delay and fast flags,
  and slice threading with one thread by default (`decode-threads`, `decode-slice-threads`), so
  the decoder holds back no frames. Untested on a Pi; the startup log should read
  `threads 1 (slice/none)`.

Still to add: a Pi 5 example `settings.txt` and a systemd service.

The software design (processes, glue state machine, message sets, OS) is in
[pi-software.md](pi-software.md).

**Your own screens:** a lightweight Wayland compositor (labwc) with full-screen
windows for FastCarPlay and the shell (Qt 6 / QML: your own pages and the factory-capture
view). The glue service (Python) raises the right one. Match the factory look:
photograph the factory screens (fonts, colors, button shapes, status bar) and build the
theme from them. FastCarPlay's idle screen can match too (`src/resource/background.bmp`,
`font.ttf`). Keep everything at the panel's native resolution so text stays sharp.

**Glue service** on the Pi ties it together:
- USB serial to the I/O node: `READY`, heartbeat, mux and switch requests, button events,
  ignition and CAN data.
- The FastCarPlay control socket: the autoconnect order and the Phones page.
- The iPod client: SYNC's Seek and play/pause go into FastCarPlay's key pipe.
- A held Voice press from the wheel (via the I/O node) goes into the key pipe as the Siri key
  when a phone is connected; the Pi tells the I/O node whether one is.

**Data for your own screens:**
- **MS-CAN** (through the I/O node): ignition, lights, doors, active audio source,
  maybe vehicle speed.
- **Hybrid data** (battery charge, engine and motor state, power flow) is on the powertrain
  HS-CAN: read at the OBD port with standard OBD or Ford diagnostic queries (allowed, §14),
  after first trying what the Maestro gets on MS-CAN.
- **GPS:** CarPlay maps use the phone's GPS. For the Pi's own pages (and the ham and scanner
  ideas in future.md), share the **factory roof GPS antenna**: an active GPS splitter (DC to the
  antenna from the radio's port only, the other output DC-blocked) between the antenna lead and
  the radio, feeding a USB GPS receiver with an external-antenna input. The radio keeps its nav
  fix. The connector is a **pink FAKRA**; confirm its color code (likely D bordeaux or H
  violet; a code Z universal jack mates with any) and measure the antenna bias voltage in
  the car (radio installed, ignition on, antenna lead unplugged at the radio: center pin to
  shell of the radio's jack, without shorting them). Fallback: a USB GPS puck under the dash.


### Wi-Fi and a desktop on the screen

**Wi-Fi page** (Settings → Wi-Fi): the **saved networks that are in range**, each with
Connect / Disconnect and Forget, signal and the Pi's IP. **EscaPi never joins Wi-Fi on its
own:** glue keeps every saved Wi-Fi connection at `connection.autoconnect no` in
NetworkManager (at start, on every refresh, every minute and when the desktop logs out, so a
network added from the desktop is caught too). **Quiet by default:** the Pi's Wi-Fi radio is **off** unless you press Scan (on this page, or
the desktop's Wi-Fi button), are joining, or are connected, so NetworkManager never sends probe
requests on its own (it scans in the background whenever the radio is on and unconnected).
After a Scan the radio stays on 90 s for picking a network, then goes off; leaving a network
turns it off; it's off at every boot (`NetworkManager.state` in the read-only image). Scans
use a random MAC. Opening the page shows the last scan's results without scanning. The
**Pi's Bluetooth is off** too (blocked at boot, BlueZ not started; the CarPlay dongle has its
own). New networks are added from the desktop
(`nmtui`, or the panel's Wi-Fi button). The Pi's Wi-Fi radio is separate from the CarPlay
dongle's, so this never touches CarPlay.

**Desktop**, like SteamOS's desktop mode, for when a keyboard and mouse are plugged in:
- **Home → Desktop**, parked only: a speed reading under 1 mph from the last 5 s, and not in
  reverse. No speed reading, or a stale one (OBD off, paused for another scan tool), counts as
  moving. A **4-8 digit passcode**
  first, set the first time (entered twice) and changeable in Settings. glue keeps only a
  salted PBKDF2 hash (`/data/glue/desktop.json`, mode 600); 5 wrong tries lock the keypad for
  60 s, doubling each time. Forgotten: delete that file over SSH.
- The session is a **nested labwc** (`labwc -C /etc/escapi/desktop`, config in
  `pi/system/desktop/`) in its own window, made fullscreen by EscaPi's labwc. A panel with
  Terminal (Tabby, for SSH with saved hosts and its password vault), Browser (Firefox, for the
  Proxmox web UI), Files (Dolphin), Kate, CHIRP (ham radio programming; USB
  programming cables need the dialout group, set by the image), plus Ark, Okular and Gwenview from Dolphin, all in
  Breeze Dark; Wi-Fi (nmtui), the open
  windows, the clock and **Log out**; the same on right-click.
- **Log out** ends the session and glue brings Home back.
- **The car moving off** (1 mph or more), **reverse, or no fresh speed reading for 5 s**: the shell takes the screen at once and
  glue logs the session out behind it (SIGTERM to its whole process group, SIGKILL after 3 s),
  closing everything it started.
- A phone call doesn't take the screen from the desktop (it's still heard).
- **KWallet** keeps the passwords Dolphin, Kate and other KDE apps are given (SFTP, SMB),
  behind its own password; the desktop runs in its own D-Bus session (`dbus-run-session`), so
  the wallet closes when it logs out. Tabby keeps its own vault.
- **First run pre-set:** Tabby without analytics, self-updates or its welcome tab; Firefox
  without its welcome and terms screens, telemetry or studies (system policies); KWallet
  without its wizard, one Classic Blowfish wallet. Dark window frames and menus to match.
- **Nothing outlives it:** every process it starts carries a marker in its environment; when
  the desktop logs out or is stopped, glue ends its process group and every marked process,
  including SFTP workers and anything KDE moved to its own scope.
- **Its home is `/data/desktop`** (the root is read-only): files, SSH keys, Tabby's vault and
  the Firefox profile survive reboots. Tabby comes from its official arm64 release (pinned in
  `build-components.sh`); the rest from Debian.
- No on-screen keyboard: it's for when a keyboard is plugged in. Tailscale on the Pi reaches
  home machines.


### Wireless radar and OUI alerts

A passive scan of the Wi-Fi and Bluetooth signals around the car, in the spirit of the OUI-SPY
board and the Flock-You firmware: each device on a **radar view** by signal strength, and an
**alert** when one from a watched manufacturer shows up (Axon body cameras and in-car systems,
Cradlepoint vehicle routers, Flock Safety cameras, and any others added to the list).
- **Receive only:** it listens to what devices broadcast (Wi-Fi beacons and probe requests,
  Bluetooth LE advertisements). It never transmits, connects, or interferes with anything.
- **Radio: a radar node,** an ESP32-S3 on the powered USB hub (the same chip OUI-SPY uses),
  with our firmware: Wi-Fi in promiscuous mode hopping channels 1-13, and a passive BLE scan,
  sending one JSON line per sighting (`{"t":"seen","kind":"wifi|ble","mac","rssi","ch",
  "ssid"|"name","mfg"}`). The Pi 5's own Wi-Fi can't do promiscuous capture and stays free for
  the Wi-Fi page; its Bluetooth is the fallback for BLE alone.
- **On the Pi (glue):** the IEEE OUI list (offline file, refreshed with the image) names each
  device's maker from the first half of its MAC; a **watch list** (`/data/glue/watch-oui.json`,
  editable: OUI prefixes, SSID patterns, BLE names and manufacturer IDs, each with a label)
  flags the ones to alert on. Randomized (private) MACs are shown as such, not guessed.
- **Radar page:** devices placed by signal strength (closer = stronger) on rings; a single
  antenna gives no direction, so each device keeps a fixed angle from its address, and an arrow
  shows whether it's getting stronger or weaker. Filters: all / watched / Wi-Fi / BLE. Tap one
  for its maker, MAC, RSSI over the last minute, channel and name.
- **Alerts:** a watched device seen with a strong enough signal: a chime and a banner over any
  screen (CarPlay included), naming what it is and how strong; once per device per 10 minutes.
  Settings: alerts on or off, minimum signal.
- **Hunting antenna (plug in when wanted):** a second radar node with a directional 2.4 GHz
  antenna (panel or Yagi, ~8-14 dBi), same firmware, GPIO 4 tied to ground for the hunting role.
  When it's plugged in, the radar page's top becomes where the antenna points: glue compares
  each device's signal on it with the main node's (in the beam it's ~GAIN dB louder, behind it
  quieter) and places the device from the beam (0°) to behind (180°), on a fixed side (one
  antenna can't tell left from right). **Lock on** to a device: the hunting node stays on its
  Wi-Fi channel for fast updates, and the page shows a big signal meter with a beep that speeds
  up as the antenna points closer. Unplugged, the radar goes back to normal. A compass and tilt
  sensor on the hunting node could later give real bearings (not built). `GAIN` in `radar.py`
  (10 dB) is to calibrate against the real antenna.
- **Leonardo (ELSAG) plate readers,** being fitted alongside Axon and Flock cameras: watched
  by maker name across all three IEEE registries (MA-L, MA-M, MA-S: Leonardo's blocks are in
  the smaller two), and **logged**: each sighting goes to `/data/glue/radar-log.jsonl` (time,
  label, MAC, maker, name, signal; once per device per 10 minutes) even with alerts off. Any
  rule can log (`"log": true`). Their readers may talk through a camera's or a modem's radio
  rather than their own, so the label only fires when their own hardware is heard.
- **Car hotspots (Settings → Show car hotspots on the radar, off by default):** Ford, GM,
  Tesla, Toyota, Honda, VW group, BMW, Mercedes, Hyundai/Kia, Nissan, Stellantis, Subaru, Mazda,
  Volvo and Rivian, by maker and by their hotspot names (SYNC, FordPass, myChevrolet, Uconnect,
  ...), plus Harman and Panasonic Automotive infotainment modules; purple on the radar with a
  Cars filter, never an alert.
- **Built:** `firmware/radar-node` (frame parsing and merging host-tested), glue
  `radar.py` (OUI list, watch list in `pi/system/radar/watch.json`: Axon Enterprise, CradlePoint,
  Flock Safety, Motorola Solutions, Sierra Wireless by IEEE maker name), the Radar tile and
  page, the alert banner (its own window, over CarPlay) with a chime, and Settings → Radar
  alerts. The sim has a fake radar node (`radar demo`).
- **Privacy:** nothing is logged by default; sightings live in memory and expire after a few
  minutes. An optional log of watched sightings only (time, label, RSSI), off by default.



The Pi has no ADC and isn't a real-time I/O device. An **ESP32-S3-DevKitC-1** (a variant with PSRAM; see Board choice below) connected to
the Pi over USB does the I/O. It must be an S3: the original ESP32, C3 and C6 have no native USB
device support, so they can't act as a USB touchscreen.

Jobs:
- **Touch:** resistive touch controller presented to the Pi as a USB HID touchscreen
  (TinyUSB), plus passive reading of factory touches for the SYNC-screen button (see
  [Touch](#6-touch)).
- **Switches:** video mux, touch switch and USB router selects, with the watchdog.
- **Steering-wheel interposer:** reads the wheel's buttons and drives the radio side (see
  [Steering-wheel buttons](#8-steering-wheel-buttons-and-the-interposer-harness)).
- **MS-CAN:** built-in TWAI controller in **listen-only** mode for now (it sends nothing, not
  even ACKs or error frames), plus an SN65HVD230 transceiver, on MS-CAN
  (125 kbit/s) from the interposer. It switches to normal mode with the first feature that
  transmits, together with that feature's hardware TX cut-off.
- **Power:** ignition sense, the Pi's power button and the main buck converter's enable (see
  [Power and install](#13-power-and-install)).

### Board choice and pins

- **Any ESP32-S3-DevKitC-1 board** (Espressif's own or a clone). Espressif keeps retiring
  variants; as of December 2026 DigiKey lists the **N32R16V** (WROOM-2) as active and in stock,
  the **1U-N8R8** (WROOM-1U, external antenna connector) as active but back-ordered, and the N8,
  N8R8 and N16 as obsolete. Clones sold as "ESP32-S3 N16R8 DevKitC-1" are widely available.
  - **ESP32-S3** with a native USB port (labeled **USB**; use it, not UART).
  - **Pins:** the DevKitC-1 headers break out 36 GPIO. Boards with octal PSRAM (R8, R16) lose
    GPIO 35–37; GPIO 19/20 are the USB port. GPIO 33/34 aren't on the headers on any variant.
    That leaves about 26 (1–18, 21, 38–42, 47, 48, plus 43/44 if the UART isn't used): enough
    for the 22 below. **GPIO 44** is driven by the board's USB-to-serial chip, so it can't be an
    output; the alive line is on GPIO 3 (a strapping pin, harmless for a toggling line).
  - **WROOM-2 (N32R16V, N32R8V):** same free pins, but its 1.8V flash puts **GPIO 47/48 at
    1.8V logic**. Use them only for 1.8V-safe signals or leave them free; that still leaves ~24.
  - **WROOM-1U:** identical to WROOM-1 apart from the antenna connector. Wi-Fi is off, so no
    antenna is needed.
  - A Feather-size board (about 20 GPIO) works only with more outputs moved to the MCP23017.
- The board's RGB LED sits on GPIO 38 or 48 depending on the board revision: leave that one
  for last.
- Firmware updates go over that USB link from the Pi (esptool), so Wi-Fi stays off. With Wi-Fi
  off, ADC2 pins are usable too.

| Function | Pins |
|---|---|
| Touch X+, X−, Y+, Y− (ADC-capable; drive in Pi mode, high-impedance reads in factory mode) | 4 |
| Video mux select, touch switch select | 2 |
| USB router: 3 selects + 2 VBUS enables | 5 |
| CAN TX/RX | 2 |
| Ignition sense | 1 |
| Pi power button, main buck enable | 2 |
| Interposer: 2 wheel-side ADC inputs, bypass relay | 3 |
| Interposer: ~12 optoMOS outputs, through an **MCP23017** I²C expander | 2 |
| **Total** | **21** |

- Selects that must default to stock use pull resistors and **non-strapping GPIOs**, so they
  can't glitch during the ESP32's own reset.
- **Check the factory touch drive voltage** at the teardown. Above 3.3V (for example 5V), the
  touch pins need dividers or buffers.
- ADC: the ESP32's ADC is noisy and slightly non-linear. Set the button thresholds from values
  measured on the car, average touch samples, and calibrate the corners. Keep inputs within
  about 0.1–2.5V (11 dB attenuation).
- Every car-facing input gets a series resistor and TVS protection.

### Handshake with the Pi

1. Key on: the radio starts as normal, and factory video passes through.
2. The Pi boots (15–30 s). The I/O node ignores switch requests until the Pi says it's ready.
3. When its UI has rendered a full frame, the Pi sends `READY` over USB serial, then a
   heartbeat every ~250 ms.
4. Switching to the Pi takes a user action (the SYNC-screen button or the Seek− + Voice wheel
   combo), or the start-up rule below. There's no physical button.
5. **Watchdog:** if the heartbeat stops for ~1 s, or on USB disconnect or key-off, the I/O node
   switches everything back to stock.

### What shows at start-up

1. **The Ford boot runs untouched:** splash, any nav warning screen, until the factory media
   screen is fully up. The Pi decides that from the captured frames (the boot screens gone and
   a normal factory screen steady for a moment), not from a timer. If the radio shows a warning
   that needs a tap, it waits until it's been accepted.
2. **Then, if the Carlinkit has auto-connected a phone** (or connects one during this drive's
   start-up), the Pi switches to that phone's CarPlay / Android Auto screen automatically,
   with the automatic switch to the SYNC/USB source. A phone that connects before the Ford
   boot is done waits for it.
3. **No phone:** the factory screens stay up, as stock, until the SYNC-screen button is pressed
   or the Seek− + Voice combo is held.
- **Later in the drive:** if the phone drops and reconnects (Wi-Fi hiccup), the Pi goes back to
  whatever was showing before the drop; it never takes the screen from a factory page you
  opened on purpose.

---

## 5. Video

### The panel interface decides the hardware

**Found at the teardown (2026-12-09):**
- **Display board:** Xanavi NA6W-4200 "LCV6F-8 P.W.B", P#JAZ2248. Side A: a Toshiba
  **TC90A96BFG** (display / video controller; no public datasheet found), **CN804** (the
  panel's wide flex), **CN806** (board-to-board, likely video and power from the main board),
  a CCFL inverter transformer, the power supply. Side B: the two knob encoders (SW101 and the
  other, 5-pin) and little else.
- **Panel:** **Toshiba Matsushita Display LTA065B1D1F** (Ford/Xanavi label NEL75-AB1D11BA;
  sellers cross-reference it to **LT065CA45000** and Ford 9L1T-18K931-CA/CB), 6.5", CCFL
  backlit, used across 2006-2013 Ford/Lincoln SYNC 1 nav radios. **No public datasheet or
  pinout** exists for it (distributors give the PDF on request only). Its siblings in the same
  LTA065B family are documented:
  - **LTA065B1D3F** (Panelook's overview; it has no datasheet either): 800x480 WVGA, **parallel
    RGB, 1 channel, 6-bit** input on an FPC, 262k colors, 60 Hz, RGB vertical stripe, pixel
    pitch 0.180 x 0.165 mm, active area 144 x 79.24 mm, TN normally white, 1 CCFL (edge lit,
    external driver), **reverse scan U/D and L/R** (so the connector has scan-direction pins:
    expect two static pins tied high or low), -30 to 85 °C.
  - **LTA065B1D4F:** 800x480, **parallel RGB, 1 channel 6-bit, 60-pin FPC**, 60 Hz, supplies
    3.3 V (DVDD) / 5.0 V (AVDD) / 18.5 V (VGH) / -12 V (VGL) from the host, CCFL (no driver,
    3-pin 4 mm lamp connector), 157.4 x 89.7 x 12.6 mm.
  - **The D1F is reportedly the D3F with the touch panel pre-bonded** (the D3F is sold without
    touch, and the D1F's 4-wire digitizer is sold separately as a replacement), so the D3F's
    datasheet should cover our panel's video side as-is: CN804 pinout, timing, supplies, scan
    pins. A datasheet request is out to a distributor (2026-12-09).
  - Ours matches them: the same outline and label style, a CCFL inverter on the board, and a
    main flex of about 60 fine-pitch contacts into CN804.
  - **So, with high confidence: 800x480, parallel RGB 6-6-6 (18 data lines + DCLK, HSYNC,
    VSYNC, DE), 3.3 V logic, 60 Hz.** The pin-by-pin map still has to come from the board
    (continuity from CN804 to the TC90A96BFG, and the scope in the car) or the PDF from a
    distributor.
- **Touch:** replacement digitizers for this exact panel (sold as "LTA065B1D1F digitizer") are
  **4-wire resistive with a 4-pin tail**: the 4-trace flex is the touch, as plan §6 assumed.
  A spare digitizer (~$50) is the bench panel for the touch firmware.
- **Display board connectors** (confirmed by tracing the flexes):
  - **CN804:** the panel's video flex (~60 contacts).
  - **CN701:** the **4-pin resistive touch** flex (right side, in the white bracket). The touch
    switch goes in these 4 lines.
  - **CN101:** the panel's **8-trace** flex (lower left, by the power section and the red
    connector). Purpose still to confirm, likely the panel's own supply or a sensor; the red
    2-pin beside it is probably the CCFL lamp (high voltage: don't probe it powered).
  - **CN001, CN002, CN003:** the front buttons around the screen.
  - **CN806:** board-to-board to the main board; **CN541:** small header, purpose unknown.
- **Where the connectors are, assembled:** the display board's side A faces the display
  assembly's metal back plate, with no other board between. **CN804** sits under the plate and
  the black disc-slot guide, just below the disc slot (the panel's flex wraps around from the
  front through the board's slot opening). **CN701** (touch) is near the right edge, where the
  plate is notched. There's up to **15-20 mm of clearance** at the more open points between
  the plate and the main chassis.
- **Routing the intercept (no cutting):**
  - **Video:** an extension flex at CN804 (the panel's flex into it, it into CN804) with a
    side branch carrying the 22 signal lines and grounds, flat on side A under the plate, about
    5 cm left and out through the **CN806 window** into the cavity behind. Keep everything
    below and behind the slot guide, clear of the disc path.
  - **Touch:** a 4-wire extension at CN701, its tail **up the right side past the right knob's
    encoder to the top-right corner** and out there (the plate is notched at that edge).
  - **The paths, as marked on the board photo (2026-12-09):** video from CN804 left along the
    board's top edge, just under the disc slot and above IC301 / the TP610 area, about 5-6 cm
    to CN806 and out through its window; touch from CN701 up the right edge to the corner.
    Kapton tape under both runs where they cross parts; keep the touch tail clear of the
    encoder's pins and the video tail flat (no pressure on the small parts it crosses).
  - **The intercept board** (mux, touch switch, TFP410 capture out, TFP401 Pi-HDMI in) in the
    15-20 mm cavity behind the display assembly; to the Pi, two thin HDMI cables and one small
    cable (touch, mux select, power) out of the radio's rear case.
  - **To measure next:** CN804's pitch (for the extension), the clearance right over CN804 and
    along the path (the extension's connectors need ~1.5-2 mm), room beside CN806 in its
    window for a ~15 mm tail, and the open cavity's length and width (the board's size).
  - **Fallback** if no extension fits: fine wires soldered at the series resistor arrays and
    test points by CN804 (RN351, TP201/TP204), the RGB lines broken at the resistors.
- **Consequences:** the **parallel RGB** row below applies. The Pi 5 drives the panel straight
  from GPIO with **DPI** (18-bit RGB666, 800x480 at 60 Hz, 3.3 V: the same logic level). The
  factory video is captured with a parallel-RGB-to-HDMI transmitter (TFP410 class) into the
  TC358743. The mux switches ~22 lines between the TC90A96BFG and the Pi. The panel's supply
  rails (VGH/VGL and the CCFL) stay on the factory board.

They decide the capture chain, the mux and how the Pi drives the panel:

| Panel interface | Mux | Pi output to the panel | Factory video to HDMI (for capture) |
|---|---|---|---|
| **Parallel RGB (TTL)** | ~20–28 lines, bulky | **DPI direct from the Pi's GPIO** (no scaler) | TFP410-type DVI transmitter |
| **LVDS** | LVDS switch IC | HDMI (or DSI) to LVDS at the panel's exact timing | LVDS receiver (DS90CF386-type) + TFP410, or an LVDS-to-HDMI board |
| **Analog RGB** | Video switch, or relay | HDMI to analog RGB at the panel's timing | VGA-to-HDMI converter (if it accepts the timing) |

Panels of this era are often 400×234 or 800×480. Low resolution is fine for CarPlay. A 6.5"
4-wire resistive digitizer is sold for the related 8L8T units, which matches the touch plan.
Don't buy any video hardware until the panel datasheet is in hand.

### Path

```
radio video ──┬───────────────────────────────────────► [ VIDEO MUX ] ──► panel
              │ (split, buffered)                           ▲   default: radio direct
              └─► [ to HDMI ] ─► TC358743 HDMI-to-CSI ─► Pi 5 ─┘
                                                     (Pi output: DPI, or HDMI → converter)
```

- **Split, don't cut.** The radio's video feeds both the mux's direct input and the capture
  chain (a buffer for parallel RGB, an LVDS fan-out buffer for LVDS).
- **Capture:** a TC358743 HDMI-to-CSI bridge on the Pi 5's camera connector. Uncompressed and
  low-latency; the Pi sees it as a V4L2 device. Check that it accepts the panel's (possibly
  non-standard) timing. Avoid USB HDMI dongles: most compress to MJPEG.
- **On the Pi:** show captured frames on a hardware display plane and draw on a plane above it,
  with zero-copy buffers (dmabuf). Almost no CPU.
- **Pi output** at exactly the panel's native timing (resolution, refresh, sync polarity).
- **Mux:** powered from the radio side (a rail that's on whenever the radio is), never from the
  Pi, and held on "radio direct" by a pull resistor. Many mux ICs don't pass signal when
  unpowered. For analog RGB, a relay's normally closed contacts are the strongest fail-safe.
  Switch during vertical blanking where possible.

### The button on SYNC screens

The Pi draws one extra button, **only while a SYNC screen is open**. It's not a CarPlay logo:
its label is the name given to this software, in SYNC's own font, colors and button shape, so
it looks like just another SYNC button. Tapping it opens the Pi's screens.

**Detecting the SYNC screen.** The capture chain gets every factory frame, even while the mux
shows the radio directly.
- **Template match** on a small fixed region only SYNC screens have (the SYNC header or logo),
  with references for day and night colors and for each SYNC screen that shows the button.
- **Per-frame gating:** the Pi checks each frame before drawing the button on it, so the button
  never appears over a non-SYNC screen, not even for one frame.
- **Optional CAN check:** also require the active source to be SYNC.
- Checking a small region at 30 fps costs almost nothing.

**Two ways to run the path** (same hardware, a software setting):

| | A: Pi in the path only on SYNC screens (chosen) | B: Pi in the path whenever it's running |
|---|---|---|
| Other factory screens | Radio direct, no delay | Through the Pi, 1–3 frames (~16–50 ms) delay |
| Mux switching | When a SYNC screen opens and closes | Once, after boot |
| Visible effect | Possible flicker or blank frame at each switch | None after boot |
| Button appears | On the first SYNC frame, with the switch made ahead of time (below) | Next frame |

Start with A. If the switching flicker bothers you on the real panel, change to B.

**Switching ahead of time (design A).** The Pi knows the route into SYNC, so it switches
before the SYNC screen arrives instead of after detecting it:
- **Screen map:** the Pi recognizes every factory screen that has a way into SYNC (the
  home/menu screen, Phone, the audio source list, whatever the photos show), each with the
  touch zones that lead to SYNC. Same template matching as the SYNC check, on the captured
  frames it already gets.
- **Always ready:** while the mux shows the radio directly, the Pi keeps rendering the
  captured picture to its output anyway, in step with the radio's frames. A switch is then
  just the mux flipping in vertical blanking, with nothing to start up.
- **Trigger:** the I/O node reads every factory touch passively. A touch-down inside a SYNC
  zone on a mapped screen switches the mux to the Pi at once, before the factory UI reacts
  (most buttons act on release). The screen is about to change anyway, so the switch is
  hidden in that change. Other ways into SYNC trigger it too: the wheel's Voice/Phone press
  (seen by the interposer) and the active-source message on MS-CAN.
- **Then:** the button is drawn on the very first SYNC frame. If no SYNC screen shows up
  within ~1 s (a slip of the finger, a different button), the Pi has just been passing the
  factory picture through with a frame or two of delay; it switches back on the next screen
  change, so even the way back is hidden.
- **Leaving SYNC:** the same in reverse. A touch on a SYNC zone that leaves SYNC, or the
  first non-SYNC frame, switches back to radio direct.

**Entering CarPlay:**
1. A SYNC screen is open; the Pi is driving the panel with the button drawn.
2. The touch switch stays on the factory controller, so the SYNC UI works normally, and the I/O
   node reads touches passively.
3. A tap on the button: the I/O node tells the Pi, which switches from "factory + button" to
   its own screens (CarPlay or the home page). No mux switch, so no flicker.
4. The touch switch moves to the I/O node (USB HID to the Pi).
5. A "Factory" button on the Pi's screen (or the Seek− + Voice combo) returns to the factory
   picture, and the mux goes back to radio direct when you leave the SYNC screen.

**Placing the button:** the factory controller still sees the tap, so put the button over an area
that's **dead on every SYNC screen** it appears on (a title bar, logo or empty margin).
Photograph each SYNC screen, day and night, to choose the spot and copy the style. If no spot
is dead on all of them, only show it where one is.

**Fail-safe:** detection only ever adds the button. Pi off, booting or crashed means radio
direct, no button, factory as stock.

---

## 6. Touch

The factory controller and the Pi's controller can't both drive the same 4 resistive lines
(X+, X−, Y+, Y−): each garbles the other's readings.

- **Touch switch:** a 4-channel SPDT analog switch with low on-resistance (DG4053 / TS3A
  class), or a small DPDT relay pair, driven with the video mux. Default and unpowered state:
  **factory**. Powered from the radio side, like the mux.
- **Pi mode:** the I/O node drives the panel and presents a USB HID touchscreen to the Pi.
- **Factory mode:** the I/O node's same 4 pins (on the panel side of the switch) go
  high-impedance and **read** the voltages while the factory controller drives the panel. It
  has to sample in step with the controller's X/Y drive phases, so capture those phases first
  (logic analyzer, ideally a scope). That's how taps on the SYNC-screen button are detected.
- Develop the firmware on a cheap 4-wire resistive panel before the teardown.

---

## 7. Audio

### SYNC USB with an emulated iPod

SYNC's USB port is a host that accepts iPods (first-generation SYNC supports them, and since
the port has no analog dock lines, it already takes digital USB audio). The Pi presents itself
as an iPod using [oandrew/ipod-gadget](https://github.com/oandrew/ipod-gadget):
- A **kernel module** creates a USB device like a real iPod: USB Audio Class 1 plus HID (iAP
  control). On the Pi it appears as an ALSA card `iPodUSB` and `/dev/iap0`.
- A **client app** ([oandrew/ipod](https://github.com/oandrew/ipod), Go) answers SYNC's iAP
  messages, starts the stream and records a trace (the main debugging tool).
- FastCarPlay's audio goes through PipeWire to `iPodUSB`. SYNC's play, pause and track commands
  arrive over iAP and go into FastCarPlay's key pipe.

**Known:**
- **This car's SYNC plays a real iPod over USB:** the owner's 5th-generation iPod classic
  works on the SYNC USB port, so SYNC accepts iPod audio and iAP control there.
- ipod-gadget was tested by its author on a Pi Zero, BeagleBone and Nexus 5 with an Onkyo
  receiver. It only works if the host doesn't authenticate the iPod; normally only the iPod
  checks the host, and the real iPod working is consistent with that.

**Unknown:**
- Whether SYNC accepts its iAP answers. SYNC indexes the library for voice commands and may
  refuse an empty one. Likely fix: report a small fake library, such as one endless track
  called "CarPlay". The trace shows what SYNC asks for.
- Whether the module builds on current Pi kernels (written for Linux 4.x; expect patching).
- Expect a short delay from SYNC's buffering: fine for music, slight lag on prompts.

**Hardware on the Pi 5:** it can only be a USB device on its USB-C port, which is also its
power input. So:
- Power the Pi from the 5V buck converter through the **GPIO 5V and GND pins** (this skips the
  USB-C input protection, so the converter must be good: fused, clean, 5A).
- Set `usb_max_current_enable=1`, or the Pi limits its USB-A ports to 600 mA without USB-C power
  negotiation.
- Connect USB-C to SYNC (through the USB router) with **VBUS cut**, so SYNC's 5V never meets
  yours. Check on the bench that the Pi still enumerates without VBUS.
- Fallback: a Pi Zero 2 W as a dedicated iPod bridge (see [alternatives.md](alternatives.md)).

**Test first** (no teardown needed): run ipod-gadget on the Pi 5 with a USB-C power/data
splitter, or on a Pi Zero 2 W, plugged into the SYNC USB cable. Test tone
(`speaker-test -D plughw:CARD=iPodUSB,DEV=0 -c 2 -r 44100`), then music, then Seek and
play/pause from the wheel. Save the trace either way. SYNC's audio has to reach the speakers,
so this needs the factory radio back in (or a Kenwood setup that passes SYNC audio).

### Sources and calls

The radio has to be on the **SYNC/USB** source to play the Pi's audio, and it doesn't mix
sources, so CarPlay's navigation prompts are only heard there.
- **Automatic switching:** when CarPlay starts, when a call starts, and when Voice triggers
  Siri / Google Assistant, the I/O node presses
  **Media** through the interposer until MS-CAN reports SYNC/USB as the active source. Needs:
  the active-source CAN message, and whether a short Media press cycles sources.
- **Calls while on another source** (AM/FM, CD, SiriusXM, AUX): CarPlay calls go through the same iPod stream, and SYNC only
  interrupts other sources for its own Bluetooth calls, so the system does the cut-in itself:
  1. **Knowing a call started:** the dongle tells the host what each audio stream is for, with
     audio commands: phone call start/stop, Siri start/stop, nav prompt start/stop, media
     start/stop. An incoming call's ringtone already arrives as a call. FastCarPlay sees these;
     a small hook sends them as events on the control socket (`call-start`, `call-stop`, and
     the same for Siri and nav).
  2. **Cut in:** on `call-start` the glue service notes the current source (from MS-CAN) and has
     the I/O node press Media until SYNC/USB is active. The ring gives a few seconds for this.
  3. **Screen (optional):** for an incoming call, show CarPlay's call screen on the panel, and
     the caller on the top display (through the gateway).
  4. **During the call the source stays on SYNC/USB.** If it changes (a source button on the
     factory screen, a Media press), the system switches straight back, since any other source
     would cut the call audio.
  5. **Back:** on `call-stop`, return to whatever was playing before the call (the noted
     source: AM/FM band and station, CD, SiriusXM channel), with Media presses until MS-CAN
     shows it active again. The radio keeps each source's own state (station, disc track,
     channel), so going back to the source is enough.
  - Once the direct source select below works, calls use it instead of Media presses.
- **Direct source select (gateway):** if the logs show a message that selects the ACM's source
  (for example from the front controls or SYNC), the gateway sends it on the ACM's side of the
  bus: an immediate switch to SYNC/USB and back, no cycling. **The features below need this;
  with only Media presses they stay off.**
  - **Nav prompts on another source:** on `nav-start`, switch to SYNC/USB, play the prompt, and
    on `nav-stop` switch back to whatever was playing (AM/FM, CD, SiriusXM).
  - **Siri / Google Assistant:** the switch for a held Voice press (above) becomes instant too.
  - **Calls:** ring and call heard at once instead of after a few presses.
  - Test it in the car with each source: time a switch both ways, and check it comes back as it
    was (same station, same SiriusXM channel, CD resuming where it was) with no long mute. If a switch isn't close to instant, keep these off.
- **While Siri / Google Assistant is active,** the source is held on SYNC/USB like during a call:
  a source change is switched straight back, since the assistant is speaking. (A nav prompt
  doesn't hold it: a source you pick during a prompt is kept.)
- Choosing AM/FM, CD or SiriusXM on the factory screen works as normal.

### Volume

Everything plays through the radio's one volume, so the radio's knob and the wheel's Vol buttons
stay the volume control on every screen. On our screens, the factory volume popup is hidden
behind the Pi's picture, so the Pi shows its own, Pioneer-style:

- **Reading the volume:** from MS-CAN once the logs show the ACM's volume frame; until then (or
  as a backup) the shell reads the factory volume popup off the captured picture, which the
  radio keeps drawing even while the Pi's screens are up.
- **The popup:** turning the volume on our screens (knob or wheel) opens it, over CarPlay too.
  It shows the level; dragging its bar or −/+ moves the radio's volume with synthetic Vol presses,
  each one checked against the next reading. **More** opens two more sliders:
  - **Navigation** and **Siri / Assistant**, set relative to the main volume and **mixed on the
    Pi** (FastCarPlay's per-stream gain: nav prompts are its aux stream, Siri the main stream
    while Siri is active). 100% is as loud as the music; they can be quieter, not louder.
- **Calls have their own volume:** when a call starts, the radio is stepped to the volume last
  used during a call; turning it during a call sets the new call volume (saved on /data); when
  the call ends, the radio goes back to the volume from before the call.
- On factory screens the radio shows its own volume as stock; nothing changes there.
- **Fallback, if the volume can't be read reliably for the popup:** show volume changes on the
  top display (through the gateway) instead.

### AUX fallback

Only if SYNC refuses the emulated iPod: the radio's AUX input (C240B 6/7/8) with a USB DAC
and a ground-loop isolator. It has the same source limits as SYNC USB, and SYNC's Seek and
play/pause would no longer reach the Pi (the interposer covers that).

### Microphone

Wireless CarPlay needs a mic on the host for Siri, calls and voice messages. The dongle has
none, and the iPod link doesn't carry SYNC's mic back. Use a **USB mic** on the hub, mounted on
the headliner or A-pillar. (C240B 11/12, "navigation microphone out", may be SYNC's roof mic;
tapping it would need a high-impedance buffer so SYNC keeps it. Not planned.)

---

## 8. Steering-wheel buttons and the interposer harness

### How the buttons work

Per the workshop manual, the wheel buttons are a **resistor ladder**: each button puts a
different resistance on the line (nominal 51.1, 68.1, 90.9, 124, 174 and 604 Ω steps). They go
through the clockspring and column harness into the ACM: SWC1 on C240A 18/19, SWC2 (SYNC cars)
on C240A 16/17. The ACM decodes them and passes SYNC-related presses on to SYNC over MS-CAN.
- The Maestro FO1 guide confirms **SWI 2** (Blue/Orange, C240A 17) idles at about **5V to
  ground** and drops when Voice, Phone or OK is pressed. On nav cars it goes to the ACM.
- Which buttons are on which pair isn't clear from the diagram: measure on the car.

### The interposer

A plug-in harness between the car's connectors and the radio. Every pin passes straight
through except the ones we want, which are routed to the I/O node. No factory wire is cut.

```
car harness C240A/B ──► [ interposer ] ──► ACM (radio)
                            ├─ SWC1, SWC2 ──► intercept board (I/O node)
                            ├─ battery, ignition, ground ──► system power
                            └─ MS-CAN (C240B 15/16) ──► both CAN transceivers
```

| Pin | Use |
|---|---|
| C240A 1 (battery, 20 A F39) | Always-on regulator for the I/O node, with its own inline fuse |
| C240A 15 (start/run, 5 A F28) | Ignition sense only (optocoupler). Don't draw power from it |
| C240A 13 (ground) | Ground. Also a short heavy lead under a radio mounting bolt (see §13) |
| C240B 15/16 (MS-CAN) | Both ESP32 nodes |
| C240A 16–19 (SWC2, SWC1) | Through the intercept board |
| C240B 6/7/8 (AUX) | Available if the AUX fallback is ever needed |

### What the intercept board does

With the SWC lines going through the I/O node **in series** whenever it's running, it decides
what the radio sees. Only the Voice button is handled specially; every other press is
reproduced to the radio as it happens, for as long as it's held, so Vol, Seek and the rest
work as normal on every screen. Media can also be pressed synthetically, for automatic source
switching.

**The Voice button** (once the Pi is up):

| Press | A phone is connected to the dongle (CarPlay or Android Auto) | No phone connected |
|---|---|---|
| Short (released before ~1 s) | Normal Voice tap to the radio: **SYNC voice recognition** | Same |
| Held past ~1 s | **Siri / Google Assistant**, whatever screen is showing (factory radio, SYNC, the Pi's pages) | CarPlay / Android Auto **pairing**: the Pi shows its pairing page and sends `pair` to the dongle |

- The I/O node can't tell a short press from a hold until the press ends or reaches the
  threshold, so **Voice is held back**: nothing reaches the radio while it's down. A short press
  is sent to the radio on release, so SYNC voice recognition starts slightly later than stock.
- The Pi tells the I/O node over serial whether a phone is connected (from the control
  socket's `status` events), so the I/O node knows which way a hold goes.
- **Siri / Google Assistant from a factory screen:** the screen stays where it is. The
  assistant's voice comes through the iPod stream, so if the radio isn't on SYNC/USB, the
  automatic source switch (synthetic Media press) runs first, as for calls.
- Pairing another phone while one is connected is done from the Phones page.

**Seek− + Voice held together (~1 s): open the Pi's screens** from any factory screen, and
from the Pi's screens, back to the factory picture. Neither press reaches the radio.
- **Only if the two can be told apart from single presses.** On one resistor ladder, two
  buttons held together usually read as just one of them, so a combo on the same pair is
  undetectable. If Voice (SWC2, per the Maestro guide) and Seek− are on **different pairs**,
  each pair is read on its own ADC and the combo is easy. Check which pair Seek− is on
  (build-checklist step 5). If they turn out to share a pair, measure what the pair reads with
  both held; if it isn't a distinct value, pick another combo across the two pairs.
- **Timing:** Voice is already held back, so a Seek− within ~0.5 s of it makes a combo instead
  of Siri or SYNC voice. Seek− is held back ~0.3 s to see whether Voice joins it; on its own
  it then goes to the radio as normal (a seek ~0.3 s later than stock).
- The combo wins over the Voice hold: once both are down, Siri and pairing don't fire.
- Anything SYNC does on a *held* Voice press is lost (check whether SYNC uses one).
- Pi not up, or I/O node off: bypass relay off, wheel wired straight to the radio, stock
  behavior.

Circuit, per SWC pair:
1. **Wheel side:** with the wheel disconnected from the radio, the I/O node supplies its own
   reference (precision pull-up from 3.3V, through protection) and measures the button
   resistance on an ADC. The steps are far apart, so decoding is easy.
2. **Radio side:** an **optoMOS relay plus a resistor per button** (6 per pair), driven
   through the MCP23017. Switching one in presents exactly the real button's resistance.
   optoMOS outputs are floating, so the radio's reference doesn't matter (a digital pot would
   be ground-referenced and voltage-limited).
3. **Idle:** always present what the wheel shows with nothing pressed, so the radio doesn't see
   a fault or set a DTC.
4. **Bypass relay:** 4PDT (or two DPDT). **De-energized, it connects the wheel straight to the
   radio.** The I/O node energizes it only once the Pi is up, and drops it on watchdog timeout
   or key-off. The coil is gated by the "alive" line (see [Ground rules](#1-ground-rules)), so
   a frozen I/O node also drops it. While it's off, every press goes to the radio exactly as
   stock, and the optoMOS outputs are disconnected from the radio.

**Check before building:** with the radio unplugged, measure wheel-side SWC− to chassis. If
it's grounded, reference the input circuit to chassis; if floating, to the I/O node. Measure
each button's resistance across C240A 18/19 and 16/17.

### Building it

- **Radio side (male, mates with the car's plugs):** the aftermarket harness from the Kenwood
  install already has the right housings. Reuse it, or buy a second one to cut up.
- **Car side (female, mates with the radio):** a 24-pin and 16-pin factory pigtail from a
  junkyard Escape, Mariner or Tribute of the same years, or an eBay "Ford radio plug pigtail".
  Match the keying against your radio.
- Join pin-for-pin (butt splices, or solder and heat shrink), breaking out only the wanted
  lines. Label everything. Continuity-check every pin with nothing plugged in.
- Twisted pairs for SWC and CAN, short breakout leads, intercept board and relay in a small box
  behind the radio.

**Order:** pure pass-through first (check radio, SYNC and buttons work as stock), then passive
readings from the taps, then the intercept board with the bypass relay.

---

## 9. Console USB router

The console USB port has to reach three places: **SYNC** (stock: USB stick, iPod or phone on
SYNC), **the Carlinkit** (wired CarPlay / Android Auto) and **the Pi** (USB sticks, keyboard).
SYNC's single USB input is also needed for the Pi's iPod link. The console-to-SYNC cable is
already accessible behind the radio (it goes to the Kenwood now), so a router goes in between.

```
                 ┌──────────────────── USB router ─────────────────────┐
console port ────┤ Mux C: console → [ SYNC | Pi hub | Carlinkit phone ] │
SYNC (APIM) ─────┤ Mux S: SYNC → [ console | Pi 5 USB-C (iPod) ]        │
                 └─────────────── selects from the I/O node ───────────┘
```

| Mode | Console port goes to | SYNC sees | When |
|---|---|---|---|
| **Stock** (default) | SYNC | Whatever is plugged in | Pi off, booting or crashed, or chosen in the UI |
| **Pi** (normal) | Pi hub | The Pi's emulated iPod | Nothing plugged in, or a stick or keyboard |
| **Wired phone** | Carlinkit | The Pi's emulated iPod | A phone is plugged in |

- **In Pi mode, the Pi acts on what's plugged in:** a USB stick is mounted (music through the
  iPod stream, files, updates); a keyboard works in your UI; a phone (Apple vendor ID `05ac`, or
  an Android device) switches Mux C to the Carlinkit for wired CarPlay / Android Auto.
- **The radar's hunting antenna** (an ESP32-S3, Espressif `303a:1001`) plugged into the console
  port stays on the Pi hub like a stick: udev names it `/dev/radar-node-*`, glue finds it within
  3 s, and its hello (role `hunt`) puts the radar page into hunt mode. Unplugged, it goes back.
  In Stock mode the port goes to SYNC and the Pi can't see it.
- **Unplugging a wired phone:** the Pi can't see the console port then, so FastCarPlay's
  `on-disconnect-script` switches Mux C back to the Pi hub. Fallback: if no phone session starts
  within ~10 s of switching, go back to the Pi hub.
- **USB stick music:** the Pi is the default. A **music player page** on the Pi plays it through
  the iPod stream, so CarPlay nav prompts and calls still come through.
- **"Send to SYNC"**, a button on the music player page, switches to Stock: the stick (or an
  iPod or phone) goes to SYNC itself, with SYNC's own menus and voice commands. CarPlay audio
  stops while in this mode. In Stock the Pi can't see the console port, so a **"Back to Pi"**
  button on the same page returns, and every key-on starts in Pi mode again.

Hardware:
- **Muxes:** USB 2.0 high-speed switch ICs (TS3USB221, FSUSB42). Mux S is 2:1; Mux C is two
  2:1 switches cascaded, or a 4:1. Powered from the always-on supply, selects pulled to Stock.
  (DPDT signal relays with Stock on the normally closed contacts work too; test at high speed.)
- **VBUS switched separately from data,** so two supplies never connect. Stock: console VBUS
  from SYNC. Pi and phone modes: console VBUS from a TPS2051-type switch on the 5V supply
  (more charging current than SYNC gives). Don't connect the dongle's phone-side VBUS. The Pi's
  link to SYNC never connects SYNC's VBUS.
- **ESD protection** (USBLC6-2) on the console side: it's the connector people touch.
- Short, matched D+/D− pairs. Perfboard to prove it, a small PCB for the install.
- Same watchdog: if the Pi's heartbeat stops, back to Stock.

**Bench test with the Kenwood still installed:** build Mux C between the console cable and the
Kenwood. Check a stick through the Kenwood and Pi paths, a phone through the Kenwood and
Carlinkit paths, switching while plugged in, auto-switch on phone detection and the switch
back on unplug. Check how SYNC handles its USB device disappearing and coming back (it should
see an unplug, not need a power cycle).

---

## 10. Phone management

Required for this build: an editable autoconnect list and one-tap switching between wireless
phones. The Pi keeps the policy; the dongle does what it's told through FastCarPlay's control
socket.

### Dongle messages

All messages use the dongle's 16-byte header: magic `0x55aa55aa` (`0x55bb55bb` when encryption
is on), payload length, type, and the type XOR `0xffffffff`.

| Message | Direction | Payload | Use |
|---|---|---|---|
| Type 17 | Pi → dongle | 17-byte ASCII Bluetooth address (`AA:BB:CC:DD:EE:FF`) | Connect that phone |
| Type 18 | both | Paired list: per phone, the 17-char address, the name, `\n`; ends with `0x00` | Dongle sends its list. Sending it back without a phone forgets that phone; `0x00` alone clears all |
| Control 1013 (type 8) | Pi → dongle | — | Ask which paired phones are in range |
| Type 19 | dongle → Pi | Comma-separated addresses | Phones in range |
| Type 25 | dongle → Pi | JSON box info; `DevList` lists paired phones as `{id, name, type}` | Second source for the list |
| Type 15 | Pi → dongle | — | Drop the current phone |
| Control 1002 | Pi → dongle | — | Start connecting (FastCarPlay's `autoconnect = true` sends this) |
| Control 1011 / 1012 | Pi → dongle | — | Bluetooth / Wi-Fi pairing mode |
| Control 1003–1010 | dongle → Pi | — | Progress: scanning, found, not found, failed, BT and Wi-Fi connected/disconnected |

Types 17, 18 (as a delete), 19 and command 1013 come from **AutoKit**, Carlinkit's own host app
for the CPC200-CCPM and CCPA (version 2025.03.19.1126). Its code is packed with Qihoo 360 Jiagu;
it was read from a runtime dump made on the owner's own phone, for these interoperability facts
only. The rest is in FastCarPlay, carlinkit-cxx and node-carplay.

Ground rules: document protocol facts in your own words. Never commit the APK, dumps or
decompiled code. Get the app from Carlinkit or the seller (or `adb pull` from a device it's
installed on), not mirrors.

### Control socket (FastCarPlay fork)

Written and building, **not yet tested on a dongle**. Enabled with `control-socket-path`;
protocol in the fork's `docs/control-socket.md`. One command per line (plain text or JSON),
JSON lines back:
- Commands: `status`, `list`, `inrange`, `connect <address>`, `disconnect`,
  `forget <address>`, `pair`, `scan`.
- Events to every client: paired list, phones in range, connection progress, phone connected
  (name, CarPlay or Android Auto, wired or wireless) or disconnected, dongle online/offline,
  box info.

### Policy on the Pi

- **Stored:** each phone's name, address, priority and an autoconnect on/off flag.
- `autoconnect = false` in FastCarPlay, so the dongle doesn't just grab the last phone.
- **At start and after a disconnect:** `inrange`, then `connect` the highest-priority enabled
  phone that's in range (what the panel shows once one connects is in
  [What shows at start-up](#what-shows-at-start-up)); move on to the next on `device-not-found` or `connect-failed`.
- **Wired always wins:** a phone in the console port goes to the Carlinkit and takes over.

**Phones page** (Settings → Phones): paired phones with the connected one and the in-range ones marked; tap to
connect (switch); reorder priority; autoconnect toggle per phone; forget; pair a new phone with
on-screen instructions. Big buttons, one tap to switch while driving.

**Pairing shortcut:** with no phone connected, holding the wheel's Voice button opens the
CarPlay / Android Auto pairing page and puts the
dongle in pairing mode, from any screen (see
[Steering-wheel buttons](#8-steering-wheel-buttons-and-the-interposer-harness)).

**Fallback if the dongle ignores type 17 or the list rewrite:** switch by `disconnect` and
blocking the current phone on the Pi for a minute (the dongle then takes the next phone in
range); a phone with autoconnect off is disconnected as soon as it connects; forget means
block on the Pi and delete the pairing on the phone.

### To confirm on the bench

- The paired-list format, with a `log-level = 6` dump and FastCarPlay's `decoder.py`, two
  phones paired.
- Whether type 17 switches phones directly while another is connected, or needs `disconnect`
  first.
- Whether a forgotten phone stays gone after a dongle power cycle.
- Whether `pair` (1011) makes the dongle visible to a new phone.
- Record the dongle's firmware version (type 204) with each test.

### Dongle firmware

Update the dongle once on the bench to a current version, record it, and test everything
against it. After that, only update if a new version fixes something you need, and never from
AutoKit in the car: that would change the firmware under FastCarPlay without warning.

---

## 11. CAN logging

- **Early logging** uses the **OBDLink EX** at the OBD port: it switches to MS-CAN (pins 3/11)
  and has a monitor-all mode. Its output is text over USB serial, so log to a file and convert
  it for SavvyCAN with a small script. Check it keeps up with the bus; MS-CAN at 125 kbit/s is
  usually fine. If it drops frames, an ESP32-S3 with GVRET-compatible firmware (such as ESP32RET)
  on an OBD splitter feeds SavvyCAN directly.


Cluster text is a later project: see [future.md](future.md#cluster-messages).

---

## 12. Top display

The small display at the top of the dash (clock, compass, climate) is believed to be the
**FDIM**, driven by the ACM over MS-CAN. Goal: when the Pi's screens are on the panel, show our
own text there (track, next turn, phone, Pi pages), and give it back to the ACM otherwise.

**First, confirm on this car:**
- FORScan module list (OBDLink EX): is an FDIM present on this nav car? The manual draws it in
  the "without navigation" group, so this car's top display may be a different module.
- MS-CAN logging: find the ACM's frames that carry the top display's text and icons, their
  rate, and how they change with source and screen.

**Chosen: an MS-CAN gateway in the interposer.** (Showing text through the emulated iPod's track
metadata needs no hardware, so check what the top display shows for the real iPod classic too:
it may cover the simple cases. Just sending our frames next to the ACM's doesn't work: the ACM
keeps sending its own, so the display would flicker between the two.)

```
car MS-CAN (FDIM, cluster, SYNC, I/O node...) ──┬── relay (NC: straight through) ──┬── ACM
                                                │                                  │
                                         TWAI 0 + SN65HVD230            TWAI 1 + SN65HVD230
                                                └──────── gateway (ESP32-C6) ──────┘
                                                               │ USB serial
                                                               Pi
```

- **Where:** the ACM's MS-CAN pins (C240B 15/16) already pass through the interposer. The
  gateway splits them there: the ACM alone on one side, the rest of the car on the other.
- **Board: ESP32-C6-DevKitC-1.** It has **two** built-in CAN (TWAI) controllers, so no SPI CAN
  chip, and a USB serial port for the Pi link and firmware updates. Two SN65HVD230 boards from
  the pack (terminators removed; termination below). A separate board from the I/O node, so a
  gateway fault can't take the touch, switches or buttons with it, and its firmware stays small.
- **Forwarding:** every frame, both ways, unchanged, as soon as it arrives (one frame of delay,
  ~1 ms at 125 kbit/s worst case). Error frames and bus-off on one side never spread to the
  other.
- **Replacing:** while the Pi says its screens are up (and its heartbeat is alive), the ACM's
  top-display frames are rewritten with our text and icons on their way to the car side: same
  IDs, same timing as the ACM's own frames, so the FDIM sees nothing unusual. Everything else
  is untouched. When the Pi leaves its screens, the ACM's frames pass through again and the
  display returns to stock on the next frame.
- **Pi link:** USB serial: text per line/field, icons, priority, a timeout. The gateway owns the
  frame format (from the logs), so the Pi never builds raw frames.
- **Fail-safe:** a DPDT relay on CAN-H/CAN-L whose **normally closed** contacts join the two
  sides straight through. The gateway energizes it only after it's up and forwarding cleanly,
  and drops it on its own watchdog, a Pi or USB fault it can't ride out, or key-off. Unpowered
  means the bus is exactly stock. (Switching the relay can corrupt one frame in flight; CAN
  resends it.)
- **Termination:** splitting the bus moves where the ends are. Before building, with the battery
  disconnected, measure CAN-H to CAN-L on the car side of C240B 15/16 with the radio unplugged,
  and on the radio's own pins. Then terminate each half so it reads ~60 Ω like the full bus
  (a 120 Ω on the gateway side of a half that lost one end).
- **Power:** from the always-on supply, awake with the ignition like the I/O node. At key-off
  it drops the relay (bus straight through) and sleeps.

**From the logs first** (build-checklist step 2): the ACM's top-display IDs, the frame format
(characters per frame, multi-frame text, icon bits), the rate, and what the FDIM sends back, if
anything. First test in the car: replay one captured frame and see the display change.

---

## 13. Power and install

- **Always-on supply for the I/O node:** a low-quiescent 12V→3.3V or 5V regulator from C240A 1,
  fused. The I/O node sleeps at key-off and wakes on ignition. Pick a board without an
  always-on power LED.
- **Main supply for the Pi:** an automotive 12V→5V 5A buck converter **with an enable pin**,
  fed from C240A 1 (the radio's 20 A battery circuit, F39) through the interposer, with its own
  ~5 A inline fuse on the branch (roughly 2.5 A at 12V), never from the ignition pin. Feeds the
  Pi through GPIO 5V with `usb_max_current_enable=1`. Fallback: a separate fused feed from the
  battery if sharing with the radio causes whine or brownouts.
- **Ground:** C240A 13 plus a short, heavy lead (ring terminal) under one of the radio's mounting
  bolts. There's no ground strap: the radio's case grounds through the metal bracket it bolts
  to, so that bolt is its chassis ground point. Check for bare metal under the terminal (no
  paint) and continuity from the bolt to C240A 13 on the harness side, radio unplugged.
  Everything (Pi, hub, buck converter, video boards) grounds at that one point: the video goes
  into the radio, so a single ground reference avoids loops and noise on the picture and audio.
- **Ignition sense:** C240A 15 through an optocoupler.
- **Start-up:** ignition on → the I/O node enables the buck converter and the Pi boots on power.
  If the Pi is still up (key back on during the wait), nothing happens; if it has halted but
  not yet been cut, the I/O node presses its power button.
- **Shut-down:** ignition off → the I/O node waits a few minutes (a fuel stop: key back on and
  CarPlay is already up, no 15–30 s boot) → it tells the Pi to shut down → the Pi shuts down
  cleanly and halts → the I/O node sees it gone and cuts the buck converter, then deep-sleeps
  until the next ignition on.
  - **Halt detection:** the Pi's `gpio-poweroff` overlay drives a GPIO at the very end of
    shutdown; the I/O node watches that pin.
  - **Backup timeout:** if the signal never comes (the Pi hangs), cut power anyway after ~60 s.
    This is why the NVMe drive or a read-only root filesystem is preferred: an occasional hard
    cut must not corrupt anything.
  - **Low battery:** if the 12V battery falls below ~11.8V during the wait, skip the rest of the
    wait and shut down now.
  - **Pi 5 EEPROM:** set `POWER_OFF_ON_HALT=1` so a halted Pi 5 drops to near zero instead of
    ~1 W while it waits to be cut.
- **Protection:** inline fuse on every 12V feed, TVS for load dumps, series resistors and TVS on
  every input wired to the car.
- **Heat:** behind the radio gets hot in summer, with the disc drive and amp nearby. Official
  Active Cooler, a vented enclosure that draws cabin air, and check temperatures before closing
  the dash.
- **Storage:** high-endurance microSD to start; M.2 HAT+ and an NVMe SSD (128–256 GB) for the
  install, which handles heat and power loss better.
- **SYNC USB cable run:** short, shielded, from behind the radio to the router.
- **Compute Module 5** on a small carrier is an option if a Pi 5 doesn't fit behind the radio
  (see [alternatives.md](alternatives.md)).

---

## 14. Car data: gauges, Car screen, doors, locks, parking aid

### Where the data comes from

- **Listen first:** doors, liftgate, locks, vehicle speed, lights and RAP state are broadcast on
  **MS-CAN**, which the I/O node already reads at the radio connector. Decoded in glue from the
  node's `can` frames.
- **Like the Maestro, MS-CAN for body data:** the iDatalink Maestro FO1 reads **TPMS, open doors
  and battery voltage from MS-CAN** at the radio connector. **Log its requests** (Kenwood and
  Maestro still installed, I/O node or OBDLink in monitor mode) while its TPMS and gauge screens
  are up and doors are opened, then send the same requests from the I/O node at the same rate.
- **Like the Maestro, the OBD port for PCM gauges:** the Maestro has its own OBD connection for
  the engine gauges. Ours: **wires pushed into the back of the OBD port** (pins 6 CAN-H, 14 CAN-L,
  4/5 ground; no cut wires, the port still takes a scan tool) to a small **USB-CAN adapter**
  (CANable / candleLight, Linux SocketCAN) on the Pi. Glue sends standard OBD-II requests to the
  PCM (0x7E0, replies on 0x7E8), rate-limited, plus Ford mode 22 where needed (hybrid battery
  detail). This is the one exception to "nothing on HS-CAN": diagnostic requests through the
  diagnostic connector, as any scan gauge does.
  - **Shares the port:** if glue sees diagnostic requests it didn't send (a scan tool or FORScan
    plugged in), it stops polling for 30 s, so two testers never talk over each other.
  - **Fallback:** the adapter is powered from the Pi's USB, so with the Pi off it's unpowered
    and passive. An OBDLink (ELM327) in the port works too (`obd_port`), for the bench.
- **TPMS must be readable for this to be worth it:** confirm with the Maestro log, or FORScan's
  TPMS module readout, before building the TPMS view on real data.

### Gauges page

Ford-styled dials and bars, chosen by the driver from what's available: speed, RPM, coolant,
intake air, battery voltage, load, fuel level, and hybrid values once found (HV battery charge,
temperature, motor/engine state). Smooth needles (interpolated between samples), units in
the Settings page.

### Car screen

As built (Qt Quick 3D, `pi/shell/qml/CarPage.qml` and `CarModel.qml`); every state below can be
driven from the fakes until the real CAN signals are found (§15).

- **Tires:** a pressure (and temperature, if the TPMS reports it) shows **on its tire** only
  when that tire is low, or for 5 s after a tap on it (gone once the tire turns away). A **low
  tire's rubber turns amber** (the wheel stays as it is), and opening the Car page **turns the
  view to it**.
- **Doors:** any of four doors, liftgate, liftgate glass (hood if ever reported): the view
  **sweeps smoothly around the car** to it and it swings open on the model; it sweeps back when
  it closes. Several open: frame them all. A continuous camera orbit with easing, never a cut;
  the camera only moves when doors or low tires actually change.
- **Liftgate vs liftgate glass:** the GEM has a separate ajar switch for each. If MS-CAN carries
  them separately (open the glass, then the gate, while logging), the model flips up the
  **glass alone** (60°, hinged at its top edge) or the **whole liftgate**, the glass riding
  with it. If only one "liftgate ajar" signal is sent, the whole gate opens for either.
- **Idle camera:** every so often a move (about 4.2 s) to one of five spots round the car at
  varying heights, held about 6.5 s. Easing back after a drag takes the short way round.
- **Touch:** drag to turn and tilt the car (eases back 8 s after the last touch); tap a tire for
  its pressure; tap the **hood** for trouble codes (below); tap the **rear license plate** for
  the rear camera.
- **Rolling road:** while driving, the tires **turn at the car's real speed** (factory
  P235/70R16: 28.9 in across, 90.9 in around), backward in reverse, capped so the spokes never
  strobe. A single 12 ft lane (yellow edge left, white right) scrolls under the car in step
  with the tires, ahead going forward and behind in reverse. It appears above 0.5 mph, fades 4 s
  after the car stops, and hides when the view is dragged down to road level. Shown on the Car
  page, the rear camera page, the launch screen and the door warning. Speed: `speed_mph`.
- **Lights on the model:** the lenses glow for what is on, as on this car:
  - **Parking, low, high** (high wins over low, low over parking): the parking lamps, rear lamps
    and front signals glow at a low level.
  - **Turn signals and hazards** flash between full and that level (the brake lamps are the
    rear signals), on the shell's own 370 ms timer while `turn_l` / `turn_r` (stalk or hazards)
    are on; if the real CAN signal turns out to be the flasher itself, it can follow that.
  - **Braking:** brake lamps full, plus the third brake light (on the liftgate, riding with it).
  - **Fogs** only with parking or low.
  - **Reverse** bulbs light white. At the rear only the `*_lamp` bulbs light; the `brake_*` and
    `reverse_*` lenses round them keep their color.
  - **Headlight beams:** an open funnel from each headlamp, held inside the ring drawn in
    Blender until past it, fading with distance; low beam dipped 10° and dimmer, high beam level
    and longer. Light bloom, kept low.
  - **Interior lights:** the map, dome and cargo lamps glow warm and dimly light the cabin (no
    spill outside), fading in 0.4 s and out 1.2 s, from the `dome` light state (later perhaps
    door open below 10 mph instead).
- **Road lighting:** the road's brightness follows the light sensor (`light_pct`, 0 dark to 100
  full day; day when there is no reading), and so does the light on the car (dim and slightly
  cool at night). The car's lamps light the road from their places on the model: headlight
  pools starting where each beam meets the road (low beam from about 7 ft, brightest about
  16 ft out; high beam from about 18 ft), fog light pools, red tail and brake glow behind
  (flashing with that side's signal), a white reverse pool, amber front signals. Lamps on the
  road and the visible beams fade out with daylight, from 40% to gone by 65%.
- **Signal sources:** lights, signals, reverse and the interior lamps from the GEM on MS-CAN (the
  Maestro shows lighting data is there). **Brake** may be on HS-CAN only: then via the OBD-port
  adapter, or the brake-switch signal wired to an I/O node input. **Interior lamps**, if not
  broadcast: the lamp circuit to an I/O node input (optocoupler, or a divider with a clamp),
  averaged, since the lamp is PWM-dimmed. **Light level** from the automatic-headlamp sensor on
  MS-CAN, or the sensor wired to an I/O node input.
- **Reverse:** reverse engaged while the Car page is open opens the **rear camera page**; with
  the setting **Rear camera on any screen** (`reverse_any_screen`, off by default) it opens from
  any screen once booted. A tap on the rear plate opens it any time. About 1.75 s: the car spins
  to its front, the view flies through it and out the back, and the camera (QtMultimedia, the
  first video input) fades in. No guide lines (the camera draws its own). Opened while in reverse
  (by reverse itself or a plate tap), it closes when reverse is released; opened outside
  reverse, it stays until Back. Closing plays the same
  animation backward. See [future.md](future.md#rear-camera-on-the-screen) for the capture stick.
- **Look:** one soft light from above with ambient fill, satin paint (`#98b0c6`, matched to
  photos of the car), stone interior, see-through moonroof.
- **Model:** DMI's "Ford Escape Hybrid 2008" (41k faces, fine on a Pi 5), split into named parts
  in Blender (doors, hood, liftgate, liftgate glass, tires, each lamp lens and bulb, interior
  lamps) and built by `pi/tools/car-model/build_car.py --own-cabin` (naming rules in its
  [README](../pi/tools/car-model/README.md)). Loaded by the shell from `/data/escapi/car/`. Its
  license forbids redistribution (the Sketchfab "CC BY" label doesn't match the original
  readme), so it is **never committed**; without it the page uses a stand-in. A LIDAR scan of
  this car can replace it later.

### Launch screen

From the Car page, the **brake held or tapped with the accelerator past 75%** (any speed) opens
the performance page; Back is the only way out. Dials for speed, RPM, load and electric assist
(positive helping, negative regenerating), hybrid battery and accelerator bars, a brake light.
The **0-60 mph timer** arms while the brake is held, starts on release and stops at 60 mph
(interpolated between samples). Camera (every move the same smooth glide):
- **Opened at a stop** (5 mph or less): the car's front and the timer. Letting go of the brake
  (or, if it wasn't held, moving off over 0.5 mph) drops to the **tire-level camera** out from
  the rear-right tire; at 60 mph or after 25 s, whichever comes first, it rises to the **angled
  look down** from behind on the right.
- **Opened above 5 mph:** straight to the angled look down, dials only, no timer. Once the car
  is under 2 mph: the front view and the timer, then as above.
- **After a run:** stopping (under 2 mph) in the angled view returns to the front view, ready
  for another run.

### Hybrid battery

Gauges → **Battery**: the high-voltage battery's health, from its control module (BECM) the way
FORScan reads it, through the OBD-port adapter (Ford mode 22 requests; `ObdCan.ask` sends any
request to any module, and stays quiet while another tester is on the port).
- **Shown:** state of charge, pack voltage, current (in / out / rest), power, **block spread**
  (delta: highest minus lowest block, colored as a rough guide: under 150 mV, under 300 mV,
  over), temperatures (lowest to highest), and **every block** as its difference from the
  average, the weakest in red; tap a block for its voltage and resistance.
- **Internal resistance** per block, estimated from how each block's voltage moves with the
  current over many samples (needs some driving with varied load); a high-resistance block is the
  usual early sign of a failing module.
- **Trend:** once a minute while the car is on, glue logs the spread at rest and under load, SOC
  and the top temperature to `/data/glue/hv-history.jsonl`; the page draws it.
- **What to ask for is a file, not code:** `/data/glue/becm.json` lists each value's module ids,
  DID, byte position, length, scale and offset (`pi/glue/glue/hvbattery.py` describes the
  format), filled in from FORScan captures. Polled every second while the page is open, once a
  minute otherwise. Values the module doesn't answer are listed as missing.
- The sim has a fake BECM (25 blocks, a weak block, current and SOC set from the fakes).

### Trouble codes

Engine computer codes on the Car page, over the OBD-port adapter:
- **Read:** stored (mode 03), pending (07) and permanent (0A) codes and the check engine light
  (mode 01 PID 01), every minute while the car is on and on Scan.
- **Car page:** the hood (the car has no hood sensor, so it's free for this) pulses orange while
  there are codes; with the check engine light on it's solid orange and the view turns to it,
  as for a low tire. Tapping the hood opens it, moves the view over the engine bay and fades in
  the **codes page**: Scan, Clear all (tap twice), Clear / Ignore per code, descriptions of
  common codes, a check engine banner, 12 V battery voltage. Ignored codes don't count; the
  ignore list is kept with the settings.
- **Clear:** all with mode 04; one code with UDS 0x14 if the PCM accepts it, otherwise the page
  points to Clear all.
- **Later:** other modules' codes (ABS, airbag, body) over UDS 0x19.

### Door open while moving

A door, liftgate or the hood open with the car above 5 mph: a **full-screen warning** over
whatever is showing (CarPlay too), naming the door, with **Dismiss**. Dismissed, it stays away
until a door is closed and opened again, or the car stops and moves off; it goes away below
5 mph. Only while our screens
are live (on factory screens the car's own chime and cluster warn as stock).

**On the Car page** there is no full-screen warning: the page stays up with the door opening on
the model as usual, its background turns dark red (the warning's red) and a pulsing amber ⚠
shows top right. Tapping the ⚠ dismisses it until another door opens or the car stops; it also
ends when the doors close or the car slows below 5 mph.

### Door locks

**Lock / Unlock** on the Car screen, if the body module accepts it over MS-CAN: FORScan can
drive the lock actuators with a diagnostic output-control request, so the same request from the
I/O node would work. Find it on the bench with FORScan logging, check it can't do anything else,
then enable the buttons. Only while parked.

### Parking aid (reverse sensing)

The Escape's rear parking aid (four ultrasonic sensors in the rear bumper, run by the parking
aid module, PAM) beeps faster as an object gets closer. **On the rear camera page** (built,
like the 2016 Taurus): the ground behind the bumper is drawn in perspective over the picture as
one column per sensor (outer left, inner left, inner right, outer right) and rows by distance;
the box where a sensor sees something lights up, red close, then amber, then green.
- **Calibration by trial and error, on the car:** the camera page's **Adjust** button (parked)
  shows the boxes' outline with four corner handles to drag onto the ground as the camera sees
  it (a tape measure or chalk marks behind the car help), plus the bumper width, the range and
  each band's far edge (defaults: red to 12 in, amber to 24, green to 40, far green to 72).
  **Save** keeps it on /data (`/data/glue/park-overlay.json`, through glue).
- **Data:** glue's car state carries `park` (four distances in inches, null for nothing),
  from wherever the PAM's data turns out to be:
  - **Listen first:** the PAM tells the cluster or ACM what to chime over MS-CAN; that message
    likely carries a zone or beep rate, maybe per sensor, maybe only the closest. Log in reverse
    with an object moved toward each sensor in turn, near to far.
  - **Ask if needed:** FORScan reads per-sensor distances from the PAM as diagnostic data, so
    glue could request them the same way, in reverse only and rate-limited.
  - Zones only (no inches): each zone maps to a distance inside its band; a single closest
    object lights one box in its sensor's column, or across if the sensor isn't known.
- The factory chime stays as it is. In the sim: `park <ol> <il> <ir> <or>` (inches, `-` for
  nothing), `park off`.

### RAP (retained accessory power)

EscaPi follows the ACM: after key-off the radio stays on (RAP) until a front door opens or about
10 minutes pass, and so do our screens, CarPlay audio and the wheel buttons. When RAP ends (from
MS-CAN: the RAP or ACM state, or a front door opening, with a 10-minute timer in the node as the
backup), everything goes to stock and the Pi's few-minute shutdown wait (§13) starts.

---

## 15. Open questions

| Question | How to answer | Blocks |
|---|---|---|
| Panel pin map and exact timing (LTA065B1D1F: 800x480 parallel RGB666 found, §5) | Continuity CN804 to the TC90A96BFG on the bench; scope in the car; or the PDF from a distributor | Video hardware, Pi output |
| Touch drive voltage (type found: 4-wire resistive, §5) | Meter / logic analyzer in the car | Touch switch, I/O node pins |
| Factory touch drive phases | Logic analyzer or scope, in the car | Passive button taps |
| Does SYNC accept the emulated iPod? What iAP answers does it need? | iPod test, trace | Audio path (else AUX) |
| Active-source message on MS-CAN; what the ACM sends SYNC per button | CAN logging | Auto source switching |
| Does a short Media press cycle sources? | Try it while logging | Auto source switching |
| SWC ladder values, which buttons on which pair, SWC− to chassis | Meter, radio unplugged | Intercept board |
| Do type 17, the type-18 rewrite, 1013 and 1011 work on the CPC200-CCPA? | Bench, two phones | Phone management (else fallback) |
| Which dongle port takes a wired phone | Bench | USB router wiring |
| Does TC358743 capture accept the panel's timing? | In the car, after the converter is chosen | Capture chain |
| Is the mux switch visible on the panel (design A)? | Test on the real panel | A or B |
| Which module drives the top display; which ACM frames carry its text | FORScan module list, MS-CAN logging | Top display |
| Does the top display show the iPod's track title? | Real iPod on SYNC | Simple cases without the gateway |
| Maestro's MS-CAN requests for TPMS and gauges; door, lock, speed and RAP frames | Log with the Kenwood + Maestro installed, each screen up, doors and locks worked | Car screen, gauges, RAP |
| Liftgate glass and liftgate as separate MS-CAN signals? | Log while opening the glass, then the gate | Glass-only opening on the Car screen |
| Light, turn-signal, hazard, reverse and brake states: which frames, which bus | Log while working each light; brake pedal pressed and released | Lights on the model |
| BECM: module ids, DIDs and scaling for SOC, pack voltage, current, block voltages, temperatures | FORScan captures (the user's tool) | Hybrid battery page |
| Does the PCM clear a single code with UDS 0x14, or only all with mode 04? | Try on the car with a harmless stored code | Per-code Clear |
| Other modules' codes (ABS, airbag, body) over UDS 0x19: addresses and support | FORScan module list; try on the car | Codes from other modules |
| Electric assist (traction motor power, kW) and accelerator pedal position for the launch screen | OBD: PID 0x49 for the pedal; HV battery current × voltage from the BECM (mode 22) for assist; drive and log | Launch screen |
| Ambient light level (the automatic-headlamp light sensor) | Log MS-CAN at dusk and with the sensor covered; else wire the sensor to an I/O node input | Road lighting on the Car page |
| Parking aid: what the PAM broadcasts (zones, per sensor?); can it be asked for per-sensor distance? | Log in reverse, object moved toward each sensor; FORScan PAM PIDs, logged | Parking aid display |
| Interior (dome) lamp state on MS-CAN? | Log while working the dome switch and doors | Interior lights on the model (else wire to the I/O node) |
| Radar node: which ESP32-S3 board and antenna; channel-hop timing vs. catching beacons; how far a watched device is seen from the car | Bench, then driving | Wireless radar |
| Desktop: does the nested labwc go fullscreen and take focus over FastCarPlay's window? Firefox and Dolphin usable at 800x480? | Try on the Pi | Desktop |
| Lock / unlock by diagnostic request: which module and command | FORScan on the bench, logged | Door locks |
| Volume on MS-CAN: which frame and scale; volume range (0-30?); one Vol press = one step? | CAN logging while turning the knob; count steps | Volume popup, call volume |
| MS-CAN termination: where are the ends? | Ohmmeter, battery off, radio unplugged | Gateway termination |
| Is there a message that selects the ACM's source directly? How fast does it switch? | CAN logging while changing sources; replay through the gateway | Direct source select, nav-prompt cut-ins |
| Dongle audio command codes (call, nav, Siri, media, alert) on the CPC200-CCPA | Log FastCarPlay's `audio` events during each | Call / Siri cut-ins |
