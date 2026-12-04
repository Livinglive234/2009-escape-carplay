# Alternatives considered

Options that were looked at and set aside, with the reason, so they don't have to be
re-researched. The chosen design is in [plan.md](plan.md).

## CarPlay client

| Option | Why not (for now) |
|---|---|
| [react-carplay](https://github.com/rhysmorgan134/react-carplay) / node-carplay | Electron: heavy, slow to start. Was the original plan |
| [carlinkit-cxx](https://github.com/jwinarske/carlinkit-cxx) | Most efficient video path (~15–20% CPU at 1280×800 on a Pi 5), but its fast mode takes over the whole display, it's very new (June 2026), and no USB encryption support was found. Worth watching |
| DiPlay, or a port of it | Relies on an accessory identity extracted from third-party firmware |
| [mbt28/FastCarPlay](https://github.com/mbt28/FastCarPlay) (now LEHU) | Dropped the dongle and talks to phones natively; CarPlay that way needs a genuine Apple MFi authentication chip. Built for an F1C200s board. Two of its USB fixes are on our fork |

Ideas from mbt28 that were looked at and **not** taken: a music jitter buffer (the dongle
already delivers steady audio over USB), a Menu key for phone ↔ own screens, and a camera key.

## Compute

| Option | Notes |
|---|---|
| Compute Module 5 on a carrier | eMMC, smaller: better if a Pi 5 doesn't fit behind the radio. Harder for bench work. Prototype on the Pi 5, move if needed |
| Pi 4 (2–4 GB) | Enough with a native client, hardware H.264 decode runs cooler. No power button, RTC or NVMe, slower boot |
| Pi Zero 2 W | Runs FastCarPlay alone, but 512 MB is too tight for the compositor, own UI and the rest |
| Raspberry Pi Pico as the I/O node (the original plan) | Native USB and a cleaner ADC, but no CAN controller, so MS-CAN would need an extra chip. The ESP32-S3 has CAN (TWAI) built in, with a hardware listen-only mode |

## Audio

- **AUX input** (C240B 6/7/8): kept as the fallback if SYNC refuses the emulated iPod. Same
  source limits as SYNC USB, needs a DAC and ground-loop isolator, and SYNC's buttons no longer
  reach the Pi.
- **Pi Zero 2 W as a dedicated iPod bridge:** simplest power (separate power and OTG ports) and
  the easiest test rig, but the Pi 5 then has to get audio to it over a USB network or audio
  gadget link: an extra board and link to maintain. Fallback if gadget mode on the Pi 5 gives
  trouble.
- **The Pi as a Bluetooth hands-free phone to SYNC**, just for calls (SYNC then interrupts any
  source and uses its own mic). Hard to do on Linux. Not needed if automatic source switching
  works.
- **CAN transmit to select the source:** possible now that MS-CAN transmit is allowed, but
  needs the ACM's source-select message decoded. The interposer's synthetic Media press does it
  with known hardware; revisit if the Media press turns out slow or unreliable.

## Steering-wheel buttons

- **Passive ladder tap** (high-impedance read across SWC+ and SWC−): sees presses but can't stop
  them, so Voice would start SYNC voice recognition as well as Siri. Replaced by the in-series
  interposer, which also reads passively during its first build stage.
- **Reading presses from MS-CAN only:** the ACM forwards SYNC-related presses to SYNC over
  MS-CAN, so some presses are visible there with no tap at all. Useful for logging and as a
  cross-check, but same problem: SYNC still acts on them.
- **Single optoMOS on the Media line** for synthetic presses: covered by the intercept board.

## Bringing up the Pi from the factory screen

The chosen design is the SYNC-style button drawn by the Pi on SYNC screens (Pi capture). Others:

| Option | Notes |
|---|---|
| **Factory SYNC source button** | When MS-CAN shows the active source *changing* to SYNC/USB, switch to the Pi. Looks native by definition, no video hardware. Trigger on the change, not the state, or returning to the factory screen would bounce back. Could be added as an extra trigger |
| **Invisible hot zone** | The I/O node reads factory touches passively; a tap in a chosen dead area switches to the Pi. No visible button. This passive reading is part of the chosen design anyway |
| **FPGA overlay** | See below |
| **Pi always in the video path** (design B in the plan) | Same hardware as the chosen design; a software setting if mux switching flickers |

## FPGA overlay

An FPGA in the video path passes the factory picture through and replaces the pixels inside
a rectangle with a sprite, so the button is drawn with no frame buffer and essentially no
delay. The Pi uploads the sprite over SPI. Set aside because Pi capture reuses hardware and
software already being built and allows full graphics; revisit only if the capture path's
1–3 frames of delay or occasional dropped frames turn out to be unacceptable.

**Comparison with Pi capture:**

| | Pi capture (chosen) | FPGA |
|---|---|---|
| Delay on the factory picture | 1–3 frames (~16–50 ms) | Nanoseconds |
| Smoothness | Occasional dropped or repeated frame (Pi's 60 Hz isn't locked to the radio's) | Exact |
| Overlay | Anything: full graphics, video, blending | Sprites, 16 colours + alpha |
| Development | Software (Linux, Qt, V4L2) | Verilog, timing, hardware bring-up |
| Extra hardware | Video split, HDMI transmitter or converter, CSI bridge | FPGA, LVDS chips (if needed), bypass |
| Factory picture with overlay needs the Pi | Yes | No |

**Design notes, if it's ever built:**
- Every pixel passes through; x/y counters (x resets on DE, y on VSYNC) find the rectangle.
  Delay DE/HSYNC/VSYNC by the same number of clocks as the pixel data.
- Pixel clocks are low (400×234: 6–8 MHz; 800×480: 30–33 MHz). The constraint is I/O: ~50 pins
  for overlay only (18- or 24-bit RGB in and out, clock, DE, syncs, SPI), ~80 to also take the
  Pi's video and replace the mux.
- Candidates: **ECP5** (ULX3S and similar; open toolchain, native LVDS-capable I/O, DSPs:
  recommended for development), iCE40 HX8K (~107 I/O, open toolchain, no DSPs), Gowin GW2A /
  GW1NR (Tang boards; cheap, PSRAM on the Nano 9K). The iCE40 UP5K has too few I/O.
- Per interface: parallel RGB connects directly; LVDS through DS90CF386 receiver / DS90C385
  transmitter chips (or native ECP5 7:1 LVDS, harder); analog RGB by classic fast blanking
  timed from HSYNC/VSYNC.
- Graphics: 4-bit palette sprites (a 160×64 button is 5 KB) with alpha per palette entry,
  2–4 layers, double-buffered, swapped at VSYNC. SPI registers for layer position, size,
  address, enable, palette, sprite memory and status (detected resolution, frame counter,
  lock), plus an IRQ at VSYNC.
- Touch has the same problem as the chosen design: the factory controller sees taps too, so
  place the button over a dead area. Full touch emulation towards the radio is possible but a
  project of its own.
- Fail-safe: powered from the radio side, configuration from SPI flash in milliseconds, and a
  bypass (relay or LVDS 2:1 mux) driven by "configuration done" plus a lock signal.
- Steps: teardown → pure pass-through (the most important step) → solid rectangle → sprite and
  SPI upload → alpha, layers → touch zone and bypass → custom PCB.
- Effort: a dev board is ~$20–100; weeks to months of work.

## Phone management

The protocol came from analysing AutoKit's code (runtime dump from the owner's phone; the APK
itself is Jiagu-packed and wasn't unpacked). Capturing USB traffic between AutoKit in an
Android emulator and the dongle (usbmon + Wireshark) was the planned alternative and would
still work to double-check behaviour.
