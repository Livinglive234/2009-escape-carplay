# Shopping list

Parts and tools in the order they are needed (see [build-checklist.md](build-checklist.md)). Prices are
rough; check current ones. **Wishlist** = good gift items. **Buy** = cheap, get it now.

Already owned:
- **12V bench supply** (fixed voltage): bench power for the ESP32s, and
  later the buck converter tests.
- **Simpson 260:** 12V feeds, fuses, continuity and the steering-wheel ladder voltages. See the
  notes at the end.
- **Crimping kit:** power, ground and butt splices.
- **Small HDMI screen:** the CarPlay test screen until the factory panel is wired. If it has
  touch over USB, FastCarPlay can use it for bench testing.
- **OBDLink EX:** FORScan (module list, cluster part number, configuration backups), and CAN
  sniffing on HS-CAN or MS-CAN for the early logging.

---

## Phase 1: CarPlay on the bench (needed now)

| Item | Approx. | Where |
|---|---|---|
| Raspberry Pi 5, 4 GB | $60–80 | **Wishlist** (as a kit with the next 3 rows) |
| Official Active Cooler | $5–10 | Wishlist (kit) |
| Official 27 W USB-C power supply (bench) | $12–15 | Wishlist (kit) |
| High-endurance microSD, 64 GB | $10–15 | Wishlist (kit) |
| Carlinkit CPC200-CCPA (if not already owned) | $80–130 | **Wishlist** |
| USB mic | $10–20 | Buy |
| micro-HDMI to HDMI cable | $8 | Buy |
| 12V→USB-C car charger, PD, 27 W+ (Pi in the car for testing) | $15–25 | Buy |

A car USB-C charger usually gives 5V/3A, so the Pi limits its USB ports to 600 mA total: enough
for the dongle and a mic. The proper 5V/5A supply comes with the install.

## Phase 2: CAN logging and the SYNC iPod test (needed soon)

| Item | Approx. | Where |
|---|---|---|
| ESP32-S3-DevKitC-1: Espressif **N32R16V** (DigiKey, active, ~$16) or **1U-N8R8**, or a clone ("ESP32-S3 N16R8"): I/O node. See [plan §4](plan.md#4-io-node-esp32-s3) | $10–20 | Buy |
| Optional: OBD-II splitter or breakout, only if sniffing with the XIAO alongside the OBDLink (MS-CAN on pins 3/11) | $10–20 | Optional |
| USB-C power/data splitter (iPod test from the Pi 5) | $10–15 | Buy |
| Optional: Pi Zero 2 W + micro-USB OTG data cable (known-good iPod test rig) | $20 | Optional |
| Breadboard, Dupont jumpers, header pins | $15 | Buy |
| Parts kit: resistors, PC817 optocouplers, SMAJ TVS diodes, a few AQY212 optoMOS | $20–30 | Buy |

The iPod test needs SYNC's audio to reach the speakers, so the factory radio has to be back
in (unless the Kenwood/Maestro setup passes SYNC audio). Plug into the SYNC USB cable (the end
now going to the Kenwood).

## Tools (strictly needed, not yet owned)

| Item | Approx. | Where | Why |
|---|---|---|---|
| Cheap digital multimeter | $20–40 | Buy | High input impedance for logic, touch and 3.3V signals, where the Simpson would load the circuit |
| Soldering iron (Pinecil or similar), solder, flux, heat shrink (skip if owned) | $40–60 | Buy or wishlist | Headers, ESP32 wiring, removing the CAN boards' terminators |
| Cheap 8-channel logic analyzer (24 MHz) | $15 | Buy | Touch lines, SPI, UART, CAN timing |
| Plastic trim tools + basic socket and Torx set | $15–30 | Buy | Pulling the radio and bezel without damage |
| ESD wrist strap + mat | $15–25 | Buy | Before opening the factory radio |
| 12V battery maintainer or charger | $40–70 | **Wishlist** | Long sessions with the ignition on drain the 12V battery |

**Hybrid note:** in Ready mode the engine may start by itself to charge the 12V battery. Only
do that outdoors, never in a closed garage.

## Interposer harness ([plan §8](plan.md#8-steering-wheel-buttons-and-the-interposer-harness))

| Item | Approx. | Where |
|---|---|---|
| Factory 24-pin + 16-pin radio plug pigtail (junkyard or eBay; match your radio's connectors) | $10–30 | Buy |
| Second aftermarket Ford radio harness to cut up (or reuse the Kenwood one after the swap) | $15–30 | Buy |
| Butt splices, heat shrink, twisted pair wire, labels | $15 | Buy |
| SN65HVD230 CAN transceiver boards (pack of 5+; remove their 120 Ω terminators): the I/O node, the gateway (2), and spares | $8 | Buy |
| ESP32-C6-DevKitC-1 (two CAN controllers): top-display gateway, [plan §12](plan.md#12-top-display) | $10 | Buy |
| DPDT signal relay (gateway bypass), 120 Ω resistors | $5 | Buy |
| Intercept board: ~12 AQY212 optoMOS, an MCP23017 I/O expander, 1% resistors, a 4PDT relay (or 2 × DPDT), perfboard, small box | $25–40 | Buy |

## Phase 3: after the radio teardown (needed, can't be chosen yet)

These depend on the panel interface ([plan §5](plan.md#5-video)). Don't buy them yet:
- Converter from the radio's video to HDMI (TFP410, LVDS receiver, or VGA-to-HDMI) and a video
  splitter or buffer
- HDMI-to-CSI capture bridge (TC358743 board)
- Video mux; Pi-to-panel converter (unless the Pi drives DPI directly); touch switch
- A faster logic analyzer **only if** the panel is parallel RGB (DSLogic U3Pro16/32 class,
  $100–300). **Wishlist** candidate
- A cheap 4-wire resistive touch panel, to develop the touch firmware (can be bought earlier)

## Phase 4: console USB router ([plan §9](plan.md#9-console-usb-router))

- USB 2.0 mux breakouts (TS3USB221 / FSUSB42) or DPDT signal relays
- TPS2051 power switches, USBLC6-2 ESD protection
- Spare USB cables to cut

## Phase 5: install ([plan §13](plan.md#13-power-and-install))

- 12V→5V 5A automotive buck converter with an enable pin, and a low-quiescent always-on
  regulator
- Inline fuses, TVS, automotive wire and connectors, a heavy ground lead
- **Powered USB hub** (required: the system has more USB devices than the Pi has ports)
- USB-C data-only cable or adapter (VBUS cut) for the Pi → SYNC link
- Enclosure, mounting hardware
- Optional: M.2 HAT+ and NVMe SSD (128–256 GB)

---

## OBD gauges

- USB-CAN adapter with candleLight / gs_usb firmware (CANable 2.0 or similar), for the PCM
  gauges on HS-CAN through the back of the OBD port
- OBD-II port back-probe pins or crimp terminals for the J1962 connector (pins 4, 5, 6, 14),
  twisted pair to the adapter

## Wireless radar ([plan §3](plan.md#wireless-radar-and-oui-alerts))

- ESP32-S3 board with an external antenna connector (U.FL / IPEX), e.g. an ESP32-S3 DevKitC-1U
  or a XIAO ESP32S3 with its external antenna; any S3 works, a PCB antenna just hears less
- 2.4 GHz antenna (U.FL pigtail to an SMA bulkhead and a small stick or puck antenna, mounted
  where it sees out of the car: rear window, roof liner edge)
- Short USB-C cable to the powered hub

---

## Not strictly needed

**Oscilloscope.** A logic analyzer only sees 0s and 1s. A scope shows real voltages over time,
which helps with:
- **Passive touch reading (the main one):** the factory controller's X/Y drive phases are
  analog. Reading them needs to see the phases and how long each takes to settle.
- **Power noise:** buck converter ripple causes audio whine and RF noise.
- **CAN levels:** checking taps and transceivers don't distort the bus.
- **12V transients** and the ladder voltage on a press.

All low-frequency, so a cheap scope covers them (the FNIRSI 1014D on the wishlist).
The project works without one, but the touch reading involves more guesswork.

Also nice, not needed: 3D printer, thermal camera, microscope, hot air station, a quality
multimeter. No spare factory radio needed: it's out of the car (the Kenwood is in), so the
unpowered teardown happens on the bench; powered measurements happen in the car.

## Suggested wishlist (priority order)

1. **Pi 5 4 GB kit** (cooler, 27 W supply, microSD): ~$90–120
2. **Carlinkit CPC200-CCPA**, if not already owned: ~$80–130
3. **Battery maintainer**: ~$40–70
4. **Oscilloscope: FNIRSI 1014D** (2-channel, 100 MHz, 7" benchtop, $159; the "Plus" kit at
   ~$171 adds a P4100 high-voltage probe, not needed here). Powered from a 5 V USB adapter.
   Capture the four touch lines two at a time.

Buy Phase 2 and the cheap tools now: all under ~$200, and CAN logging can start with the
Kenwood still installed.

## Notes on the Simpson 260

- **Good for:** 12V feeds, grounds, fuses, continuity (power off), and the ladder voltages on
  the DC volts ranges.
- **It loads the circuit** (20 kΩ per volt of range on DC), so readings on high-impedance or
  3.3V signals (touch lines, logic) will be off, and may disturb them. Use the digital meter or
  logic analyzer there.
- **Don't use the ohms ranges on anything connected to electronics,** even powered off: the
  meter pushes current from its internal battery. Unplug the module first, or measure on the
  harness side only.
