# 2009 Escape Hybrid: CarPlay in the factory nav unit

Goal: keep the factory look (integrated nav radio and panel) and add CarPlay / Android Auto,
plus your own screens, by putting a Raspberry Pi, a Carlinkit dongle and two ESP32-S3 boards
behind the radio. The factory system stays the default and keeps working as stock whenever the
added system is off, booting or crashed.

Status: planning. Nothing has been opened, bought or built yet. The full design is in
[docs/plan.md](docs/plan.md).

## Architecture

```
iPhone/Android --wireless or wired--> Carlinkit CPC200-CCPA --USB--> Raspberry Pi 5 (FastCarPlay + own UI)

Video
  factory radio video --+--------------------------> [ VIDEO MUX ] --> integrated LCD panel
                        |                                 ^   (default: factory direct)
                        +--> to HDMI --> CSI capture --> Pi (factory frame + CarPlay icon on
                                                         SYNC screens, CarPlay, own pages)

Audio
  Pi --USB-C (emulated iPod)--> SYNC (APIM) --> ACM --> speakers   (radio on SYNC/USB source)

Inputs
  touch panel --> touch switch --> factory controller (default) | ESP32-S3 -> Pi (USB HID)
  steering wheel ladder --> interposer --> ESP32-S3 (pass / swallow / synthesize) --> ACM
  MS-CAN (listen-only) --> ESP32-S3: ignition, active source, button messages
  console USB port --> USB router --> SYNC (default) | Pi hub | Carlinkit (wired phone)

Cluster (separate project)
  Pi --> ESP32 node --> MS-CAN custom ID (transmit) --> patched cluster firmware
```

## Decisions so far

- **CarPlay host:** Carlinkit CPC200-CCPA with [FastCarPlay](https://github.com/niellun/FastCarPlay)
  (native C++) on a **Raspberry Pi 5, 4 GB**. The dongle supports wired and wireless CarPlay
  and Android Auto. FastCarPlay was chosen over react-carplay for its low load, fast start, USB
  encryption support, connect/disconnect scripts and key pipe. Our changes live on the
  `escape` branch of a fork ([Livinglive234/FastCarPlay](https://github.com/Livinglive234/FastCarPlay)),
  including phone management: an editable autoconnect list and switching between wireless phones.
- **Not using DiPlay** or a port of it: it relies on an accessory identity extracted from
  third-party firmware.
- **Audio:** over SYNC's USB port, with the Pi emulating an iPod
  ([ipod-gadget](https://github.com/oandrew/ipod-gadget)). The radio's AUX input (C240B 6/7/8)
  is the fallback if SYNC rejects the emulated iPod.
- **Video:** a mux defaults to the factory picture. On SYNC screens, the Pi captures the
  factory video and draws a CarPlay icon styled like the SYNC UI. Tapping it brings up the Pi's
  screens. An FPGA overlay is documented as an alternative.
- **I/O:** an ESP32-S3-DevKitC-1-N8 handles touch, the steering-wheel interposer, the video,
  touch and USB switches, ignition and Pi power, and listen-only MS-CAN.
- **CAN:** the CarPlay system is **receive-only** (hardware listen-only mode). The one exception
  is the separate cluster project: a dedicated ESP32 node (XIAO ESP32S3) sends a single custom
  ID on MS-CAN, rate-limited, with a hardware TX cut-off.
- **Steering-wheel buttons:** an analog resistor ladder into the ACM (C240A 16–19), per the
  workshop manual. The ACM passes SYNC-related presses on to SYNC over MS-CAN. A plug-in
  **interposer harness** puts the ESP32 in series, so it can pass, swallow or synthesize presses,
  with a relay bypass to stock.
- **Fail-safe everywhere:** the video mux, touch switch, USB router and button interposer all
  default to stock when unpowered, and a heartbeat watchdog on the ESP32 returns them to stock
  if the Pi stops.
- The car currently has a Kenwood DMX957XR with an iDatalink Maestro (FO1 harness). The
  factory radio is the target; keep the Kenwood setup working until the swap.

## Open questions

- Factory radio is 9L8T-18K931-BC (NA6W-4202BF); see [docs/hardware.md](docs/hardware.md).
  Still need the LCD panel part number (read inside the unit).
- Panel interface (analog RGB, parallel RGB or LVDS), resolution and timing. This decides the
  capture chain, the mux and the Pi's video output.
- Touch panel type (likely 4-wire resistive) and its drive voltage (3.3V or 5V).
- Whether SYNC accepts the emulated iPod, and what iAP responses it needs (library indexing).
- The MS-CAN message for the active audio source, and which button presses the ACM sends to
  SYNC.
- Whether a short press of Media/Voice cycles sources (for automatic switching to SYNC).
- Confirm the SWC1 ladder: measure resistance across C240A 18/19 per button with the radio
  unplugged.
- Confirm on the dongle the phone-management messages found in AutoKit: type 17 to connect
  a specific phone, a type-18 list rewrite to forget one (plan Part 11).
- Which port on the dongle takes a wired phone.
- Which bus the instrument cluster listens on (diagram set 14).

## Docs

- [docs/plan.md](docs/plan.md): full system design
- [docs/shopping-list.md](docs/shopping-list.md): parts and tools by phase
- [docs/build-checklist.md](docs/build-checklist.md): staged build plan
- [docs/connectors.md](docs/connectors.md): factory connector pinouts
- [docs/hardware.md](docs/hardware.md): radio identification and research notes
- [docs/service-manual/README.md](docs/service-manual/README.md): index of the local Ford workshop manual pages (content gitignored)
- [docs/future.md](docs/future.md): for later (rear camera, ham radio)
- [docs/links.md](docs/links.md): references
