# Shopping list: what's strictly needed

Working in the car, with what you already have:
- **12V bench supply** (fixed): powers the ESP32 and bench tests away from the car, and later
  the buck converter tests.
- **Simpson 260:** fine for 12V feeds, fuses, continuity and the steering-wheel ladder
  voltages (on the DC volts ranges). See the notes at the end.
- **Crimping kit:** fine for power and ground wiring.

Prices are rough; check current ones. **Wishlist** = good gift items. **Buy** = cheap, get it
yourself now.

---

## Phase 1: CarPlay working on a test screen (needed now)

| Item | Approx. | Where |
|---|---|---|
| Raspberry Pi 5, 4 GB | $60–80 | **Wishlist** (as a kit with the next 3 rows) |
| Official Active Cooler | $5–10 | Wishlist (kit) |
| Official 27 W USB-C power supply (bench) | $12–15 | Wishlist (kit) |
| High-endurance microSD, 64 GB | $10–15 | Wishlist (kit) |
| Carlinkit CPC200-CCPA (if you don't have it yet) | $80–130 | **Wishlist** |
| Small HDMI screen, 7" (test screen until the factory screen is wired) | $40–60 | **Wishlist** |
| USB mic | $10–20 | Buy |
| micro-HDMI to HDMI cable | $8 | Buy |
| 12V→USB-C car charger, PD, 27 W+ (powering the Pi in the car for testing) | $15–25 | Buy |

Note on in-car power for testing: a car USB-C charger usually gives 5V/3A, so the Pi limits its
USB ports to 600 mA total. That's enough for the dongle and a mic. The proper 5V/5A supply comes
with the install.

## Phase 2: CAN logging and the SYNC iPod test (needed soon)

| Item | Approx. | Where |
|---|---|---|
| ESP32-S3-DevKitC-1-**N8** (or N8R2; not N8R8): CarPlay I/O node | $10–15 | Buy |
| Seeed XIAO ESP32S3 (or Waveshare ESP32-S3-Zero): cluster node, and CAN sniffer to start | $8–14 | Buy |
| SN65HVD230 CAN transceiver boards, ×2 (pack) | $8 | Buy |
| OBD-II splitter or breakout (MS-CAN on pins 3/11, alongside the OBDLink). Useful for CAN logging now; the interposer replaces it later | $10–20 | Buy |
| USB-C power/data splitter (for SYNC iPod tests from the Pi 5) | $10–15 | Buy |
| Optional: Pi Zero 2 W + micro-USB OTG data cable (known-good iPod test rig) | $20 | Optional |
| Breadboard, Dupont jumpers, header pins | $15 | Buy |
| Basic parts kit: resistors, PC817 optocouplers, SMAJ TVS diodes, optoMOS (AQY212) | $20–30 | Buy |

**SYNC test caveat:** to hear the emulated iPod, SYNC's audio has to reach the speakers. That
means the factory radio has to be back in, unless your Kenwood/Maestro setup still passes SYNC
audio. Plug the Zero into the SYNC cable (the end now going to the Kenwood).

## Interposer harness (Part 10 of [plan.md](plan.md))

| Item | Approx. | Where |
|---|---|---|
| Factory 24-pin + 16-pin radio plug pigtail (junkyard or eBay; match your radio's connectors) | $10–30 | Buy |
| Second aftermarket Ford radio harness to cut up (or reuse the Kenwood one after the swap) | $15–30 | Buy |
| Butt splices, heat shrink, twisted pair wire, labels | $15 | Buy |
| Later, the intercept board: ~12 optoMOS (AQY212), 1% resistors, a 4PDT relay (or 2 × DPDT), perfboard, small box | $25–40 | Buy |

## Tools you don't have yet (strictly needed)

| Item | Approx. | Where | Why |
|---|---|---|---|
| Cheap digital multimeter | $20–40 | Buy | High input impedance for logic, touch and 3.3V signals, where the Simpson would load the circuit |
| Soldering iron (Pinecil or similar) + solder, flux, heat shrink (skip if you have one) | $40–60 | Buy or wishlist | Headers, ESP32 wiring, removing the CAN boards' termination resistors |
| Cheap 8-channel logic analyzer (24 MHz) | $15 | Buy | Touch lines, SPI, UART, CAN timing |
| Plastic trim tools + basic socket and Torx set | $15–30 | Buy | Pulling the radio and bezel without damage |
| ESD wrist strap + mat | $15–25 | Buy | Before opening the factory radio |
| 12V battery maintainer or charger | $40–70 | **Wishlist** | Long sessions with the ignition on will drain the 12V battery |

**Hybrid note:** if you put the car in Ready mode to keep the 12V battery charged instead, the
engine may start by itself. Only do that outdoors, never in a closed garage.

## Phase 3: after the radio teardown (needed, but can't be chosen yet)

These depend on the screen interface. Don't buy them yet:
- Video converter to HDMI (TFP410, LVDS receiver, or VGA-to-HDMI) and a video splitter or buffer
- HDMI-to-CSI capture bridge (TC358743 board). This doesn't depend on the panel, but check Pi 5
  support first.
- Video mux, scaler (if the Pi isn't driving DPI directly), touch switch
- USB router parts: USB 2.0 mux ICs, TPS2051 power switches, USBLC6-2
- A faster logic analyzer, **only if** the panel is parallel RGB (DSLogic U3Pro16/32 class,
  $100–300). **Wishlist** candidate.

## Phase 4: install (needed later)

- 12V→5V 5A automotive buck converter with an enable pin, plus a low-quiescent always-on regulator
- Inline fuses, fuse taps, TVS, automotive wire and connectors
- Powered USB hub
- Enclosure, mounting hardware
- Optional: M.2 HAT+ and NVMe SSD (an SD card works to start)

## Not strictly needed

**Oscilloscope.** The logic analyzer only sees 0s and 1s. A scope shows actual voltages over
time, which helps with:
- **The touch hot zone (the main one):** the factory controller's X/Y drive phases are
  analog voltages. To read them passively, you need to see the phases and how long each
  takes to settle.
- **Power noise:** ripple from the buck converters causes audio whine and RF noise.
- **CAN levels:** checking your taps and transceivers don't distort the bus.
- **12V transients** and the steering-wheel ladder's voltage on a press.

All of these are low-frequency, so a **cheap handheld or USB scope (~$60–100, FNIRSI class)**
covers them. A bench scope is nicer, not necessary. You can do the project without one, but
the hot zone will involve more guesswork.

Also good to have, but the project works without them: 3D printer, thermal camera,
microscope, hot air station, a quality multimeter, and a spare factory radio. The spare radio is
the most valuable of these: it lets you do the teardown without taking yours out of service.

---

## Suggested wishlist (in priority order)

1. **Pi 5 4 GB kit** (cooler, 27 W supply, microSD): ~$90–120
2. **Carlinkit CPC200-CCPA**, if you don't have it: ~$80–130
3. **7" HDMI test screen**: ~$40–60
4. **Battery maintainer**: ~$40–70
5. **Spare factory radio** (9L8T-18K931 or a matching 8L8T): ~$50–200
6. **Oscilloscope**: a handheld/USB one (~$60–100) covers this project; a bench scope (Rigol
   DHO800 / Siglent class, ~$400–600) if someone's feeling generous

Buy everything in Phase 2 and the cheap tools yourself now. It's all under ~$200 total, and it
lets you start CAN logging this week with the Kenwood still installed.

## Notes on the Simpson 260

- **Good for:** 12V feeds, grounds, fuses, continuity (with power off), and the steering-wheel
  ladder voltages on the DC volts ranges.
- **It loads the circuit** (20 kΩ per volt of range on DC), so readings on high-impedance or
  3.3V signals (touch lines, logic) will be off, and the meter may disturb them. Use the digital
  meter or logic analyzer there.
- **Don't use the ohms ranges on anything connected to electronics,** even powered off: the
  meter pushes current from its internal battery, which sensitive inputs may not like. Unplug
  the module first, or measure on the harness side only.
