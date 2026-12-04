# 2009 Escape CarPlay: gaps, hardware, audio and cluster-message plan

Design plan for the whole system: gaps in the original plan, hardware choices, audio over SYNC,
video passthrough and overlay, USB routing, the steering-wheel interposer, and cluster messages.
Pin references are from [connectors.md](connectors.md). Parts by phase are in
[shopping-list.md](shopping-list.md).

---

## Part 1: Gaps

### 1. Microphone (missing from the plan)

With wireless CarPlay, the device the phone connects to has to supply the mic for Siri,
calls and voice messages. The CPC200-CCPA has no mic, and FastCarPlay expects one on
the host (it supports Siri and calls). Nothing in the plan covers it.

Options:
- **USB mic on the Pi**, mounted on the headliner or the A-pillar. This is the simplest
  and is supported by FastCarPlay.
- **Factory mic.** C240B 11/12 is labelled "Navigation microphone out", which may be the
  roof mic SYNC uses. Trace it in the manual first: if the signal comes from the APIM,
  you would need a high-impedance tap or a relay so SYNC keeps its mic.

SYNC USB audio doesn't help here: the iPod link carries audio from the Pi to SYNC only, not
SYNC's mic back to the Pi. So the USB mic stays in the plan.

**Add to the checklist:** a mic in the step 1 bench test, so you check call quality before
the install.

### 2. The touch screen can't simply be split

Both the factory controller and the Pi's controller would drive the same 4 resistive
lines (X+, X-, Y+, Y-). With both connected, each one garbles the other's readings.

Fix: put an analog switch on the 4 touch lines, driven by the same signal as the video mux.
- Use a 4-channel SPDT analog switch with low on-resistance (for example a DG4053/TS3A
  part), or a small DPDT signal relay pair.
- Default state, and the state when the Pi is unpowered or crashed: **factory**. The radio
  must keep working if the Pi is dead.
- The Pi side needs its own resistive touch controller that shows up as a USB HID
  touchscreen. The ESP32-S3 does this; see Part 2.

This matters more now that the Pi will run its own screens, because the Pi needs working
touch everywhere, not just in CarPlay.

### 3. Steering-wheel buttons (mostly solved by SYNC USB audio)

With audio going in through SYNC's USB port as an emulated iPod (Part 3), SYNC passes the
media buttons to the Pi over iAP. **While the radio is on the SYNC/USB source:**

| Button | Goes to | Pi sees it? |
|---|---|---|
| Vol+ / Vol- | Radio (sets volume) | No, and doesn't need to |
| Seek+ / Seek- | SYNC → iPod "next/previous track" | **Yes** |
| Play/pause (on screen or SYNC) | SYNC → iPod | **Yes** |
| Media/Voice (push to talk) | SYNC voice recognition | No |
| Send/End (phone) | SYNC phone | No |

That covers music. What it doesn't give you:
- **Siri** from the wheel (Media/Voice goes to SYNC, not the Pi). Use the CarPlay Siri
  button on screen, "Hey Siri", or a physical button.
- **Switching between the factory and Pi screens** from the wheel. Use a physical button or a
  touch gesture, read by the ESP32.
- **Anything when the radio is on another source** (FM, disc).

**Check MS-CAN before tapping anything.** The buttons are a resistor ladder from the wheel,
through the clockspring and column harness, into the ACM (C240A 16–19). The ACM decodes them,
and it talks to SYNC (APIM) over MS-CAN. SYNC has no direct wire from the wheel, so the ACM
almost certainly **forwards SYNC-related presses (Media/Voice, Send/End, and Seek in SYNC
mode) as MS-CAN messages.** If so, the ESP32 can see those presses passively, with no ladder
tap at all.
- **Test:** log MS-CAN while pressing each button, in different sources (FM, SYNC/USB, a SYNC
  phone call). Note which presses produce messages and which stay inside the ACM (volume
  probably does).
- **Catch:** SYNC still acts on those presses. A Voice press starts SYNC voice recognition
  even if the Pi also uses it to trigger Siri. Look for a combination SYNC ignores (a long
  press, or a button SYNC doesn't use in that state) before mapping it.
- **Never tap at the wheel or clockspring:** the clockspring also carries the airbag
  circuits. If you ever need the ladder, tap at the ACM connector.

So the **analog ladder tap is now optional.** Skip it at first. If you later want Siri or
screen switching on the wheel, add it then, with these rules:
- High input impedance (≥100 kΩ, ideally buffered), so the radio still reads the buttons.
- Measure across SWC+ and SWC−, not to chassis ground.
- A series resistor plus a clamp or TVS diode on each input against 12V transients.
- Measure each button's voltage on the car before setting thresholds.

### 4. Selecting the source, and phone calls

The radio has to be on the **SYNC/USB** source for the Pi's audio to play. CAN stays
receive-only, so nothing switches the source automatically.

- **Day to day:** leave the radio on SYNC/USB. All media comes from CarPlay anyway, so this
  is mostly a one-time habit. Choose FM or disc on the factory screen when you want them.
- **The catch is calls.** CarPlay routes calls through the Pi, and so through the same USB
  audio stream. **If the radio is on FM when a call comes in, you won't hear it.** SYNC only
  interrupts other sources for its own Bluetooth calls, not for iPod audio.
  - Simplest: accept it, and stay on SYNC/USB while driving with CarPlay.
  - Later option: the Pi also connects to SYNC over Bluetooth as a hands-free phone, just for
    calls. SYNC then interrupts any source and uses its own mic. Hard to do on Linux; treat it
    as a stretch goal.
  - Later option: CAN transmit to select the source. Against the receive-only rule; only with
    logs.
- **Mixing:** the radio won't mix FM and the Pi's audio, so nav prompts from CarPlay are only
  heard on the SYNC/USB source.

None of this is specific to SYNC: **the AUX input has the same limits** (manual source
selection, calls missed on FM, no mixing). SYNC USB is better on every count except
protocol risk: digital audio with no ground-loop noise, and the seek and play/pause buttons
reach the Pi.

Keep the **AUX input (C240B 6/7/8)** only as the fallback if SYNC refuses the emulated iPod.
The Pi side would then need a DAC and a ground-loop isolator, and the button tap (gap 3)
would no longer be optional.

### 5. The screen interface decides most of the hardware

The whole video path (scaler, mux) depends on what the panel uses:

| Panel interface | What it means |
|---|---|
| **Parallel RGB (TTL/DPI)** | ~20–28 lines to switch, so a mux is bulky. But a Pi can drive DPI directly from its GPIO header, **with no HDMI scaler needed**. |
| **LVDS** | 4–5 differential pairs. Mux with an LVDS switch IC. Pi needs HDMI→LVDS (or DSI→LVDS) at the panel's exact timing. |
| **Analog RGB** | 3 colours + sync. Easy to mux with a video switch. Pi needs HDMI→analog RGB at the panel's timing (15 kHz-style timing can be fiddly). |

Era-typical 6.5" nav panels are often 400×234 or 800×480. Low resolution is fine for
CarPlay; its layout adapts.

**Recommended order:** do the step 1 bench test (cheap, independent), then open the radio.
Don't buy any video hardware until the panel part number and datasheet are in hand.

### 6. Smaller items

- **Pi power and shutdown:** the Pi needs constant battery power (C240A 1) plus an
  ignition-sense input (C240A 15, start/run). Power is cut by the Pi after a clean shutdown,
  not by the key. See Part 2 for how the Pi 5 helps.
- **Boot time:** a Pi takes 15–30 s to boot. Decide whether to accept it or keep the Pi in
  a low-power state for a short time after key-off (for example, a gas stop).
- **Heat:** the area behind the radio gets hot in summer, and the disc drive and amp add
  more. Plan for active cooling and check temperatures before closing the dash.
- **Cabling to SYNC:** the SYNC USB port is in the console, wired back to the SYNC module
  (APIM). Plan a USB run from behind the radio to that port, or tap into its cable. Keep it
  short and use a good shielded cable.

---

## Part 2: Which Pi

Running your own screens (not just CarPlay) changes the design. The Pi becomes the second
"head unit": the mux has just two states, **factory** and **Pi**, and the Pi switches
between its own pages (CarPlay, gauges, hybrid display, settings) internally. That's
simpler than adding more mux states.

### Recommendation: **Raspberry Pi 5, 4 GB**

Reasons:
- **Headroom.** The CarPlay client (FastCarPlay, native C++) is light, so the Pi 5 has most of
  its CPU free for your own UI, the SYNC link, logging and side projects. 4 GB is plenty;
  2 GB would run this stack, but leaves little room for side projects.
- **H.264.** The Pi 5 has no hardware H.264 decoder (only HEVC), but its CPU easily
  software-decodes CarPlay's stream at a small panel's resolution. This isn't a problem,
  but don't buy it expecting hardware decoding.
- **Power button and low-power off.** The Pi 5 has a power-button connector and can be set
  to a very low-draw off state (`POWER_OFF_ON_HALT=1` in the EEPROM config). An ignition
  signal can "press" the button to wake it, and the Pi can halt itself after key-off. That
  covers most of the clean-shutdown problem without a separate power-management board.
- **Built-in RTC.** It has a battery connector, so logs and the clock stay correct without
  network time.
- **NVMe over PCIe.** You can boot from an M.2 SSD instead of an SD card, which handles heat
  and sudden power loss better. (A high-endurance SD card is the minimum if you stay on SD.)
- **DPI output still works.** If the panel turns out to be parallel RGB, the Pi 5 can drive
  it directly from GPIO.

Power: the Pi 5 wants 5V/5A for full USB current. On a 3A supply, it limits USB current
(600 mA total), which is enough for the dongle and a mic. Use a proper automotive 12V→5V
buck converter rated at 5A, with a fuse on the input.

**Alternative: Compute Module 5** on a small carrier board. It has eMMC instead of an SD card
and is smaller, so it fits behind the radio more easily. Better for the final install;
harder for bench work. A reasonable path: prototype on a Pi 5, then move to a CM5 if space
is tight.

**Pi 4 (2–4 GB):** with a native client it's enough, and its hardware H.264 decoder runs cooler.
But it lacks the power button, RTC and PCIe NVMe, and boots slower. A fine choice if you
already own one.

**Pi Zero 2 W:** FastCarPlay alone runs on it, but 512 MB is too tight for a compositor, your
own UI and the rest. Use it for the SYNC iPod test only.

### Offload the I/O to an ESP32-S3

The Pi lacks an ADC and is a poor real-time I/O device. An **ESP32-S3** dev board connected
to the Pi over USB handles it. It must be the **S3** (or S2): the original ESP32, C3 and C6
have no native USB device support, so they can't act as a USB touchscreen.

- **Resistive touch controller:** reads the 4 touch lines and presents a **USB HID
  touchscreen** to the Pi (TinyUSB). This solves gap 2.
- **Screen switch button:** reads a physical button (and later, optionally, the
  steering-wheel ladders on 2 ADC channels; see gap 3).
- **MS-CAN:** its built-in CAN controller (TWAI) plus an SN65HVD230 3.3V transceiver reads
  C240B 15/16. Run TWAI in **listen-only mode**, which enforces the receive-only rule in
  hardware. No separate USB-CAN adapter is needed.
- **Ignition, reverse, video mux, touch switch and Pi power:** see the next section.

ADC caveats: the ESP32's ADC is noisier and less linear than the Pico's.
- It's fine for the button ladder: set thresholds from values measured on the car.
- For touch, average several samples and calibrate the corners.
- Keep inputs within roughly 0.1-2.5 V (11 dB attenuation) with your dividers.
- Use ADC1 pins only. ADC2 is unusable while Wi-Fi is on.

Wi-Fi is optional, but useful for firmware updates with the dash closed. It's 2.4 GHz only;
the Carlinkit connects to the phone over 5 GHz, so they shouldn't interfere.

For low key-off draw, pick a board with an efficient regulator and no always-on power LED,
and use deep sleep with wake-on-ignition.

This also frees the Pi's GPIO header for DPI video if the panel needs it.

### Factory video passes through by default

The Pi system sits between the radio's video output and the panel, but it **switches**
between the two sources. It does not overlay one on the other. The rule: **the panel shows
the factory picture unless the Pi has actively asked for it, and is still alive.** That
covers boot, crashes, a dead Pi, and an unplugged ESP32.

**Hardware: the default state must be factory**
- **Mux select line:** a pull resistor holds it on **factory**. The ESP32 drives it to "Pi"
  only when allowed. Use a non-strapping GPIO on the S3, so the pin can't glitch during the
  ESP32's own reset or boot.
- **Power the mux from the radio's side.** Many mux and analog-switch ICs don't pass signal
  when unpowered, and can load the lines through their protection diodes. Power the mux
  (and the touch switch) from a rail that's on whenever the radio is on, such as a rail
  inside the radio, or from switched 12V through its own regulator. Don't power it from the
  Pi.
- **Relay alternative:** a relay's normally closed contacts pass the factory signal with no
  power at all. That's the strongest fail-safe, and it's fine for analog RGB and the touch
  lines. It's not suitable for LVDS, and is bulky for parallel RGB (~24 lines).
- **Touch switch:** use the same select signal and the same factory default.

**Software handshake**
1. Key on: the radio and panel start as normal, and factory video passes through.
2. The Pi boots (15-30 s). The ESP32 ignores any "switch" requests until the Pi says it's
   ready.
3. When its UI has rendered a full frame, the Pi sends `READY` over USB serial, then sends a
   heartbeat every ~250 ms.
4. Switching to the Pi takes a user action (button, steering-wheel button or gesture), or
   automatically on events you choose, such as the phone connecting to CarPlay.
5. **Watchdog:** if the heartbeat stops for ~1 s, the ESP32 switches back to factory. The
   same happens on USB disconnect or key-off.
6. **Reverse:** if the car shows a backup camera on the nav screen, the ESP32 reads the
   reverse signal (Green/Purple reverse wire in the Axxess guide, still to confirm on the
   factory harness) and forces factory while in reverse.
7. Switch during vertical blanking where the mux and timing allow, to avoid tearing. A brief
   blank when switching is acceptable.

**If you want a true overlay later** (for example, a small CarPlay direction prompt drawn
over the factory map): the Pi would have to capture the factory video and output a combined
image, so the Pi would always be in the video path. That adds latency, needs a capture
device for the panel's interface, and loses the passthrough fail-safe unless a bypass is
added. Start with switching.

### Data for your own screens

- **MS-CAN** (C240B 15/16, receive-only): body and infotainment data, such as ignition,
  lights, door status, and maybe vehicle speed. Read by the ESP32-S3's CAN controller in
  listen-only mode (see above).
- **Hybrid data** (battery charge, engine and motor state, power flow) is on the
  **powertrain HS-CAN**, which the plan rules out. A read-only option that doesn't touch the
  harness: an OBD-II CAN adapter at the OBD port, set to listen-only or limited to standard
  OBD/Ford diagnostic queries. Decide whether that fits your "no powertrain CAN" rule before
  designing those screens.
- **GPS:** the factory GPS antenna feeds the radio. For the Pi, a cheap USB GPS puck is
  easier, and useful for logging and your own map pages (CarPlay maps use the phone's GPS).

### Software layout

**CarPlay client: [FastCarPlay](https://github.com/niellun/FastCarPlay)** (C++, SDL2, FFmpeg,
libusb; GPL-3). Chosen over react-carplay (Electron) and
[carlinkit-cxx](https://github.com/jwinarske/carlinkit-cxx):
- Light: built to run on a Pi Zero 2 W, and starts in about a second.
- Supports the **USB encryption** newer Carlinkit firmware can use. Check `encryption` in
  `settings.txt` if the dongle stops working after a firmware update.
- **`on-connect-script` / `on-disconnect-script`:** when the phone connects, tell the ESP32
  to switch the screen to the Pi and press Media to select SYNC.
- **Named pipe for keys** (`/tmp/fastcarplay_pipe`): the SYNC iPod client forwards Seek and
  play/pause into it.
- Mic support (Siri, calls); audio through PipeWire for navigation ducking (multi-channel
  needs PipeWire or PulseAudio, not bare ALSA).
- Set `width`/`height` to the panel's native resolution once it's known.

**FastCarPlay's known gaps, and what they mean here:**
- **Multi-touch:** not supported, but irrelevant: a 4-wire resistive panel only senses one
  point. Single touch covers taps, swipes and scrolling; Maps' pinch-zoom is replaced by its
  +/− buttons.
- **Some Android Auto keys unmapped:** minor. The keys this build uses are mapped (play,
  pause, play/pause toggle, next, previous, Siri, accept/reject call, home). The key pipe takes
  **single bytes (1–255)**, so map pipe commands to those codes, not to the arrow-key codes.
- **No autoconnect list editing or phone switching:** required for this build. Added by
  extending FastCarPlay; see **Part 11**.
- **Navigation prompts over music need PipeWire** (or PulseAudio); plain ALSA drops the
  second channel. Run PipeWire and route its output to the `iPodUSB` device.

**carlinkit-cxx** is worth watching: it has the most efficient video path (measured ~15–20%
CPU at 1280×800 on a Pi 5), but its fast mode takes over the whole display, it's very new
(June 2026), and I didn't find support for the USB encryption.

**Your own screens:** run a lightweight Wayland compositor (for example labwc) with two
full-screen windows: FastCarPlay and your own UI app (Qt/QML, Flutter, or a web page in a
kiosk browser). The ESP32 sends a "next page" event from a button or gesture, and the Pi
raises the right window. Alternatively, fork FastCarPlay and add pages in SDL; slower for
building interfaces.

**Glue:** a small Pi service ties things together:
- USB serial to the CarPlay ESP32: touch is native HID, but heartbeat, `READY`, button events
  and mux state go over serial.
- USB serial to the cluster node: text, priority, timeout.
- The iPod client: SYNC commands go into FastCarPlay's pipe.

Keep the UI at the panel's native resolution so text stays sharp.

---

## Part 3: Audio over SYNC USB (emulated iPod)

### How it works

SYNC's USB port is a host that accepts iPods. The Pi presents itself as an iPod over USB,
using [oandrew/ipod-gadget](https://github.com/oandrew/ipod-gadget):

- A **kernel module** creates a USB device with two interfaces, like a real iPod: USB Audio
  Class 1 (the sound) and HID (iAP control messages). On the Pi it shows up as an ALSA sound
  card called `iPodUSB` plus a `/dev/iap0` device.
- A **client app** ([oandrew/ipod](https://github.com/oandrew/ipod), Go) answers SYNC's iAP
  messages and starts the audio stream. It can also record a trace of the conversation, which
  is the main debugging tool.
- CarPlay's audio (from FastCarPlay) plays to the `iPodUSB` card. SYNC's play, pause and
  track commands arrive over iAP and get mapped to CarPlay media controls.

### What's known, and what isn't

- Known: the project was tested on a Pi Zero, a BeagleBone Black and a Nexus 5, with an Onkyo
  receiver as the host. Last updated August 2025.
- Known: it only works if the host doesn't ask the iPod to prove it's genuine. Normally only
  the iPod checks the host, so this is likely fine, but it's unconfirmed for SYNC.
- Known: first-generation SYNC supports iPods over its USB port. Since that port has no
  analog dock connection, SYNC must already take digital USB audio from an iPod, which is
  what ipod-gadget provides.
- **Unknown: whether SYNC accepts this emulated iPod's iAP responses.** SYNC indexes the
  iPod's library (for voice commands like "play artist"), so it will probably ask for
  library data. If it finds an empty library, it may refuse to play. The likely fix is having
  the client report a small fake library, such as one endless track called "CarPlay".
  Use the trace file to see what SYNC asks for.
- Unknown: whether the kernel module builds cleanly on current Pi kernels. It was written for
  Linux 4.x; expect some patching.
- Expect a short delay from SYNC's buffering. Fine for music; nav prompts and touch sounds
  will lag slightly.

### Step 1: prove it with a Pi Zero 2 W (cheap, before anything else)

The Zero 2 W is the easiest board for this test: it has a separate power port and a USB OTG
data port, so there's no power hack.

1. Build the kernel module and client app on the Zero 2 W.
2. In the car: power the Zero from a USB power bank on its PWR port, and connect its **data**
   port (the one labelled USB) to SYNC's USB port.
3. Select SYNC/USB on the radio. Check that SYNC sees an iPod.
4. Play a test tone (`speaker-test -D plughw:CARD=iPodUSB,DEV=0 -c 2 -r 44100`), then music.
5. Press Seek+/- on the wheel and check the commands show up in the trace.
6. Save the trace either way. If it fails, the trace shows what SYNC expected.

This needs no teardown, no video work and no Carlinkit, so you can do it now, alongside the
CarPlay bench test.

### Step 2: the final setup

Two ways:

- **Pi 5 does it directly (fewer boards).** The Pi 5 can only act as a USB device on its USB-C
  port, which is also its power input:
  - Power the Pi from your 5V buck converter through the **GPIO 5V and GND pins**. That skips
    the Pi's USB-C input protection, so the buck converter must be good (fused, clean
    output, rated 5A).
  - Set `usb_max_current_enable=1` in `config.txt`. Without USB-C power negotiation, the Pi
    otherwise limits its USB-A ports to 600 mA.
  - Connect USB-C to SYNC with **VBUS (the 5V wire) cut**, so SYNC's 5V and your supply never
    connect. Use a data-only adapter, or modify a cable. Test on the bench that the Pi still
    shows up as a device without VBUS.
- **Keep the Zero 2 W as a dedicated audio bridge.** Simplest power, and the proven test
  setup. But the Pi 5 has to get audio to it (over a USB network link or a USB audio gadget),
  so that's an extra board and an extra link to maintain.

Start with the Pi 5 option. Fall back to the Zero bridge if gadget mode gives trouble.

---

## Part 4: Cluster messages (custom CAN ID)

The cluster project (separate) will patch the cluster firmware to show text received on a
custom CAN ID. This system supplies the text: Pi → USB → a **dedicated transmit node** →
CAN → cluster.

- **Separate node.** The CarPlay ESP32-S3 stays in hardware listen-only mode. A second small
  ESP32 (an S3 or C3; both have the TWAI CAN controller) does the transmitting. Its firmware
  only ever sends the one custom ID, rate-limited (for example, at most 10 frames/s). Add a
  physical jumper or switch on its TX line so you can cut transmit in hardware.
- **Bus:** MS-CAN if the cluster listens there. Check diagram set 14 in the manual. Avoid
  HS-CAN (powertrain) if at all possible.
- **Picking the ID:** log every ID on the bus over long drives (startup, shutdown, all hybrid
  modes). Choose one that never appears, with a high number so it has low priority.
- **Text format:** split longer text into frames with a sequence number. Include a message
  timeout, so the cluster drops the text if the Pi stops refreshing it. The cluster's own
  warnings always override custom text (enforced in the cluster firmware).
- **Pi side:** the cluster node appears as a USB serial port. The Pi sends text with
  priority and timeout; the node handles the CAN framing.

---

## Part 5: Hardware list

### Is a Pi 5 enough?

Yes, with room to spare. Expected load:

| Task | Load on a Pi 5 |
|---|---|
| FastCarPlay + H.264 software decode at panel resolution | Light–moderate: the biggest single load |
| Your own UI pages | Light–moderate, depending on what they draw |
| iPod emulation to SYNC (USB audio + iAP) | Light |
| Serial to the two ESP32s, CAN decoding, logging | Very light |

That leaves most of the CPU free for other projects. The one kind of side project that would
be heavy is **video recording** (for example, a dashcam): the Pi 5 has no hardware H.264
encoder, so recording uses a lot of CPU. Even then, CPU and cooling matter more than RAM.

**4 GB is the right size.** 8 GB is no longer needed with a native CarPlay client.

### USB ports

The Pi 5 has 4 USB-A ports plus USB-C (used for the iPod link to SYNC):

1. Carlinkit dongle
2. USB mic
3. ESP32-S3: CarPlay I/O (touch, buttons, mux, power, listen-only CAN)
4. ESP32: cluster message node (CAN transmit)

That fills all 4 ports. For a GPS, camera or anything else, add a small **powered** USB hub,
or use the Pi's GPIO UART for a GPS (only if the GPIO isn't needed for DPI video).

### Core

- Raspberry Pi 5, 4 GB
- Official Raspberry Pi **Active Cooler** (clips on, plugs into the Pi 5 fan header, speed
  controlled by temperature). The official M.2 HAT+ stacks above it on standoffs. In the car,
  use a vented enclosure, and make sure the fan draws in air from the cabin rather than
  recirculating hot air behind the dash.
- M.2 HAT + NVMe SSD (128–256 GB is plenty), or a high-endurance SD card to start
- Carlinkit CPC200-CCPA (FastCarPlay supports the Carlinkit "Autobox" dongles; check `lsusb` for the vendor and product ID)
- USB mic (lapel or small boundary mic, on a cable to the headliner or A-pillar)

### Microcontrollers and CAN

- **CarPlay I/O node: ESP32-S3-DevKitC-1-N8** (8 MB flash, no PSRAM), or **N8R2** (quad
  PSRAM). Avoid the common **N8R8/N16R8** for this node: their octal PSRAM takes GPIO 35–37,
  and this node needs nearly every pin (see the pin budget below). Good clones are fine. Use
  the port labelled **USB** (native, needed for the HID touchscreen), not **UART**.
- **Cluster node: Seeed XIAO ESP32S3** (or a Waveshare ESP32-S3-Zero). Tiny, native USB-C, and
  it only needs 2 pins (CAN TX/RX). Same chip, so the same tools and code.

**Pin budget for the CarPlay I/O node** (roughly 20–25 GPIO):

| Function | Pins |
|---|---|
| Touch lines X+, X−, Y+, Y− (ADC-capable). The same 4 pins act as the touch controller in Pi mode and read passively (high impedance) in factory mode, since both are on the panel side of the touch switch | 4 |
| Video mux select, touch switch select | 2 |
| USB router: 3 selects + 2 VBUS enables | 5 |
| CAN TX/RX | 2 |
| Ignition sense, reverse sense, physical button | 3 |
| Pi power button, main buck enable | 2 |
| Media-button press (optoMOS) | 1 |
| Steering-wheel ladder ADC (optional) | 2 |

- ADC: use ADC1 pins (GPIO 1–10) for touch and the ladder. This node doesn't need Wi-Fi, so with
  Wi-Fi off, ADC2 is usable too.
- **Check the factory touch drive voltage** during the teardown. If it's above 3.3V (for
  example 5V), the touch pins need dividers or buffers, which complicates using the same pins
  for both roles.
- 2 × **SN65HVD230** CAN transceiver boards (3.3V, often sold as "VP230"). Most have a 120 Ω
  termination resistor on the board: **remove it** (or cut its jumper). The car's bus is
  already terminated at both ends, and a third terminator weakens the signal.
- Twisted pair wire for CAN (or a pair taken from Cat5 cable)
- optoMOS relays (AQY212 / G3VM type) for simulated steering-wheel presses, plus a resistor
  assortment to match the measured button values
- PC817 optocouplers for ignition and reverse sense (isolated from the car, simpler than
  dividers)
- Protection: TVS diodes (SMAJ series) and series resistors on anything wired to the car
- Bench parts: breadboard, Dupont jumpers, perfboard or a small custom PCB for the final
  build, JST or Molex connectors
- A cheap 4-wire resistive touch panel, to develop the touch firmware before the teardown
- Software: ESP-IDF or Arduino-ESP32 (both include TinyUSB for HID and the TWAI CAN
  driver)

### Audio

- Optional: Pi Zero 2 W + micro-USB data cable + power bank, as a known-good SYNC iPod test rig
  (Part 3). The Pi 5 can do the test itself with a USB-C power/data splitter.
- USB-C data-only adapter or cable (VBUS cut): Pi 5 → SYNC USB
- USB extension or a cable route from behind the radio to the console SYNC port

### Power

- **Always-on supply for the ESP32-S3:** a small 12V→3.3V or 5V regulator with low quiescent
  current, from constant battery power (C240A 1). This lets the ESP32 watch the ignition
  and manage shutdown.
- **Main supply for the Pi:** an automotive 12V→5V buck converter rated 5A, **with an enable
  pin**. The ESP32 turns it on at ignition and off after the Pi has shut down cleanly. Feed
  the Pi through the GPIO 5V pins (needed for the iPod USB link), with
  `usb_max_current_enable=1`.
- Inline fuses on each 12V feed, a TVS diode for load dumps, and fuse taps or splices on the
  radio harness for battery, ignition and ground

### Video (wait until the radio is open)

- Scaler or converter matched to the panel (HDMI → LVDS / analog RGB), or none if the Pi
  drives DPI directly
- Video mux matched to the interface, powered from the radio side and defaulting to factory
- Touch switch: 4-channel analog switch (or a relay pair), defaulting to factory

### Bench and development tools

- Bench power supply (adjustable, ≥5A at 12V) for the radio and cluster
- Multimeter, and a **logic analyzer**. A cheap 8-channel 24 MHz one is fine for touch,
  UART, SPI and CAN. **Capturing parallel RGB video timing needs more**: 16–32 channels at
  ≥100 MS/s (DSLogic U3Pro16/32 class), because the pixel clock is ~30 MHz on an 800×480
  panel.
- **OBDLink EX (already owned):** for FORScan: module list, the cluster's part number,
  configuration backups, tests. It also reaches MS-CAN, but it's a poor fit for long logging of
  all traffic.
- **CAN sniffing:** use one of the ESP32-S3 boards with GVRET-compatible firmware (for example
  collin80's ESP32RET; check that it supports the S3), which SavvyCAN reads directly. No
  separate USB-CAN adapter is needed.
- OBD-II splitter or breakout cable, so the ESP32 sniffer and the OBDLink can both connect.
  On Fords, MS-CAN is on OBD pins 3/11 and HS-CAN is on 6/14.
- A small HDMI touchscreen, for CarPlay bench testing until the panel is known
- **Cluster project:** 1–2 junkyard clusters with the same part number. You'll also need an
  EEPROM reader (a CH341A with a SOIC clip is common for 24Cxx/93Cxx chips) and the MCU's
  programmer or debugger. Which programmer depends on the chip, so wait until it's identified.

### Buy now, versus later

- **Now:** Pi 5, Active Cooler, storage, Carlinkit, USB mic, ESP32-S3-DevKitC-1-N8 + XIAO ESP32S3,
  2 × SN65HVD230, OBD splitter, logic analyzer, HDMI bench screen, breadboard parts
- **For the USB router bench test (Part 6):** USB 2.0 mux breakouts (TS3USB221/FSUSB42) or
  DPDT signal relays, TPS2051 power switches, USBLC6-2 ESD protection, spare USB cables to cut
- **After the radio teardown:** scaler, video mux, touch switch
- **When installing:** power supplies, fuses, harness taps, enclosure
- **After identifying the cluster chip:** programmer, EEPROM tools, junkyard clusters

---

## Part 6: USB routing for the console port

The console USB port is the one place a user plugs things in. It needs to reach three
places:

1. **SYNC**, for stock behaviour (USB stick, iPod or phone on SYNC media)
2. **CarPlay / Android Auto** through the Carlinkit
3. **The Pi**: USB sticks (media, files, updates), a keyboard

SYNC's USB host line is also needed for the **Pi's iPod link** (Part 3). So SYNC's single USB
input and the console port both need switching. The console-to-SYNC cable is already
accessible (it currently goes to the Kenwood), so a switch box goes in between: console
cable → **USB router** → SYNC cable.

### Routing

```
                       ┌──────────────── USB router ────────────────┐
console port ──────────┤ Mux C: console → [SYNC | Pi hub | Carlinkit]│
                       │                                            │
SYNC (APIM) ───────────┤ Mux S: SYNC → [console | Pi 5 USB-C gadget]│
                       └────────── select lines from ESP32 ─────────┘
```

| Mode | Console port goes to | SYNC sees | When |
|---|---|---|---|
| **Stock** (default) | SYNC | Whatever is plugged in | Pi off, booting or crashed; or chosen in the UI |
| **Pi** (normal when running) | Pi hub | The Pi's emulated iPod (CarPlay audio) | Pi is up, nothing plugged in, or a stick or keyboard |
| **Wired CarPlay / AA** | Carlinkit's phone input | The Pi's emulated iPod (CarPlay audio) | A phone is plugged in |

- **Stock is the unpowered default**, like the video mux: if the Pi or ESP32 dies, the console
  port works exactly as from the factory.
- **In Pi mode, the Pi sees what was plugged in and acts on it:**
  - USB stick: mount it. Play its music through the iPod stream, copy files, or apply updates.
  - Keyboard: use it in your own UI.
  - Phone (Apple vendor ID `05ac`, or an Android device): switch the console to the
    **Carlinkit** for wired CarPlay / Android Auto. Optionally offer "Use with SYNC" instead.
- **"Send to SYNC"** in the UI switches to Stock mode, for an iPod or a phone on SYNC itself.
  CarPlay audio is lost while in this mode, because SYNC's USB is then on the console port.
- **Wired CarPlay / Android Auto (the dongle supports it):**
  - Plugging in a phone: the Pi sees it on its hub, then switches Mux C to the Carlinkit. The
    phone re-enumerates on the dongle, and wired CarPlay starts.
  - Unplugging: the Pi can no longer see the console port, so it relies on FastCarPlay's
    **`on-disconnect-script`** to switch Mux C back to the Pi hub, ready for the next device.
    Add a fallback: if no phone session starts within ~10 s of switching, go back to the Pi
    hub.
  - Audio still goes Pi → SYNC through the emulated iPod, so nothing changes there.
  - Wired gives a more reliable connection and better charging than wireless.
  - Confirm which port on your dongle model takes the wired phone, so you know where Mux C's
    third output connects.

### Hardware

- **Muxes:** USB 2.0 high-speed switch ICs for D+/D−. Mux S is 2:1 (TS3USB221, FSUSB42 or
  similar). Mux C is 3-way: two 2:1 switches cascaded, or a 4:1 USB 2.0 mux.
  Power them from the always-on supply, and hold the selects on Stock with pull resistors.
  The alternative is DPDT signal relays (Stock on the normally closed contacts, so it works
  with no power at all). Relays are fine at short lengths but test them at high speed.
- **VBUS:** switch the 5V separately from the data, so two supplies are never connected
  together.
  - Stock: console VBUS comes from SYNC.
  - Pi and Carlinkit modes: console VBUS comes from a power switch (TPS2051-type) fed from
    the 5V supply. This also allows more charging current than SYNC's port or the dongle
    gives. Don't connect the dongle's own phone-side VBUS.
  - The Pi's USB-C gadget link to SYNC never connects to SYNC's VBUS (already in Part 3).
- **ESD protection** on the console side (a USBLC6-2 type TVS array): it's the one connector
  people touch.
- **Signal quality:** keep D+/D− as short, matched pairs. A small custom PCB is the cleanest
  way to build this; a perfboard version is fine for proving the idea.
- **Control:** the CarPlay ESP32 drives the selects (three GPIOs plus the VBUS enables), on
  the Pi's request. The same watchdog as the video mux applies: if the Pi's heartbeat stops,
  switch back to Stock.
- **USB ports on the Pi:** Pi mode uses one more Pi port for the console. That's another
  reason for the powered hub.

### Bench test first (with the Kenwood still installed)

1. Build Mux C only, between the console cable and the Kenwood, with a Pi hub and the
   Carlinkit on the other outputs. Check that a USB stick works through the Kenwood and Pi
   paths, and a phone through the Kenwood and Carlinkit paths (wired CarPlay). Check that
   switching while plugged in recovers cleanly, including the auto-switch on phone detection
   and the switch back on disconnect.
2. Check how SYNC reacts to its USB device disappearing and reappearing when switching. It
   will see an unplug; make sure it doesn't need a power cycle.

---

## Part 7: A "native" button to bring up the Pi

Goal: something on the factory screen, styled like the factory UI, that hands the screen to
the Pi when touched.

A drawn-on button is a true **overlay**: factory video with extra pixels on top. Plain
switching between the two sources can't do that, so here are the options, cheapest first.

### Option 1: use the factory's own SYNC button (recommended first)

The ESP32 already watches MS-CAN. When the radio's active source **changes to SYNC/USB**,
switch the screen to the Pi.

- The "button" is the factory UI's own SYNC source button, so it looks native by definition.
- It matches the audio design: SYNC/USB is the Pi's audio source, so choosing it brings up
  CarPlay with its sound in one tap.
- Trigger on the **change** to SYNC, not on the state. Otherwise, going back to the factory
  screen while CarPlay audio keeps playing would immediately switch back to the Pi.
- The Pi's UI has a "Factory" button (plus a physical button) to hand the screen back.
- Needs: the CAN message for the active source, which the Media-button source switching
  needs anyway. No extra hardware.

### Option 2: an invisible "hot zone" on the factory screen

The ESP32 passively reads the factory touch lines while in factory mode. It samples the
voltages while the factory controller drives the panel, through high-impedance inputs. A
touch (or long press) in a chosen corner, or on an unused area of the factory UI, switches
to the Pi.

- No visible button, but no video hardware either.
- Moderate difficulty: the ESP32 has to sample in step with the factory controller's X/Y
  drive phases. Look at them with the logic analyzer first.
- A small sticker or engraving on the bezel can mark the zone.

### Option 3: a real drawn overlay (FPGA, after the teardown)

An FPGA in the video path passes the factory picture through and **replaces the pixels in
one rectangle** with a button image, styled from photos of the factory UI. There's no frame
buffer and essentially no delay. The Pi uploads the image over SPI, so restyling is easy.
The touch hot zone from option 2 makes it clickable.

- **Why not let the Pi draw it?** The Pi's output can't be locked to the radio's video timing,
  so it can't fill in just a rectangle. The image has to come from hardware that follows the
  radio's own pixel clock and sync, which is what an FPGA does.
- **Difficulty depends on the panel interface:**
  - Parallel RGB: the easiest. A small FPGA with enough I/O for pixels in and out (~50–60
    pins; see Part 8).
  - LVDS: harder. Needs an FPGA with LVDS receive and transmit (ECP5 class), or LVDS
    receiver/transmitter chips around a small FPGA.
  - Analog RGB: classic on-screen-display "fast blanking": switch the RGB lines to your
    graphics inside the rectangle, timed from the sync signals.
- The FPGA can **replace the video mux** too: it already has both inputs, so it can do the full
  switch to the Pi as well as the overlay.
- **Fail-safe:** the FPGA is now in the factory video path. Power it from the radio side, load
  its configuration from flash (takes milliseconds), and add a bypass (relay or mux) so the
  factory picture still reaches the panel if the FPGA fails.
- Detailed design in **Part 8**.
- This is a project in its own right. Do options 1–2 first, and decide on this once the panel
  interface is known.

### Option 4: capture the factory video on the Pi and draw the overlay there

Feed the radio's video into the Pi. The Pi shows it full-screen with any overlay on top, and
outputs the result to the panel. Everything (factory picture, overlay, CarPlay, your own
pages) becomes software on the Pi.

```
radio video ─► [to HDMI] ─► HDMI-to-CSI bridge ─► Pi 5 (camera port)
                                                     │  factory frame = bottom layer
                                                     │  overlay, CarPlay, own UI on top
                                                     ▼
panel ◄─ [ VIDEO MUX ] ◄── Pi output (scaler, or DPI direct)
            ▲
            └── radio video direct (default: Pi off, booting or crashed)
```

**The fail-safe survives:** the video mux stays. It shows the radio's video directly until
the Pi is up, then switches to the Pi's output, which now carries the factory picture with
overlays. If the Pi crashes, the watchdog switches back to direct.

**Capture hardware:**
- **HDMI-to-CSI bridge** (Toshiba TC358743 boards) into the Pi 5's camera/display connector.
  It's uncompressed and low-latency, and the Pi uses it as a V4L2 video device. Check current
  Pi 5 support and that it accepts the panel's (possibly non-standard) timing.
- Avoid USB HDMI capture dongles: most compress to MJPEG, which adds delay, blur and CPU load.
- **Getting the radio's video to HDMI:**
  - Parallel RGB: a DVI/HDMI transmitter (TI TFP410 type) takes RGB + sync directly.
  - LVDS: an LVDS receiver (DS90CF386 type) → TFP410, or a ready-made LVDS-to-HDMI board.
  - Analog RGB: a VGA-to-HDMI converter, if it accepts the timing. Many cheap ones fail on
    unusual timings.
- **Tap, don't cut:** the radio's video still has to reach the mux's direct input. Split it
  (buffered, for parallel RGB; an LVDS fan-out buffer for LVDS) so both the mux and the
  capture chain get a clean copy.

**On the Pi:**
- Show the captured frames on a hardware display plane and draw the overlay on a plane above
  it. With zero-copy buffers (dmabuf), this uses almost no CPU.
- The overlay is anything you can draw: the button, notifications, a CarPlay map in a window,
  picture-in-picture. Write it in Qt/QML or your own UI app. No FPGA work.

**Trade-offs against the FPGA:**

| | Pi capture (option 4) | FPGA (option 3) |
|---|---|---|
| Delay on the factory picture | 1–3 frames (~16–50 ms) | Nanoseconds |
| Smoothness | Occasional dropped or repeated frame, because the Pi's 60 Hz isn't locked to the radio's | Exact |
| Picture quality | Pixel-exact if captured and output at native resolution and timing; otherwise slight scaling softness | Exact |
| Overlay flexibility | Anything: full graphics, video, blending | Sprites, 16 colours + alpha |
| Development | Software (Linux, Qt, V4L2) | Verilog, timing, hardware bring-up |
| Extra hardware | Video tap, HDMI transmitter or converter, CSI bridge | FPGA, LVDS chips (if needed), bypass |
| Pi needed for factory picture with overlay | Yes (direct mux fallback without) | No |

For a factory nav UI, 1–3 frames of delay is barely noticeable, mostly as slightly slower touch
feedback. Touch has the same problem as option 3: the factory controller also sees taps on
the overlay, so place it over dead areas, or emulate touch towards the radio.

**Recommendation:** with your Pi/software focus, **option 4 is probably the better path.**
It reuses the mux, the Pi, and the UI you're already building, and it allows far more than a
button. Use the FPGA (Part 8) only if the delay or smoothness turns out to be unacceptable.

### Styling the Pi's own UI to match

Whichever trigger you use, the Pi's pages will feel integrated if they match the factory look.
Photograph the factory screens (fonts, colours, button shapes, the status bar) and build your
own UI theme from them. FastCarPlay has a custom background and font too
(`src/resource/background.bmp`, `font.ttf`), so its idle screen can match as well.

---

## Part 8: FPGA overlay, detailed design (alternative to option 4)

### What the FPGA does

Every pixel from the radio passes through the FPGA on its way to the panel. The FPGA counts
pixels and lines, so it always knows the current (x, y). Inside the button rectangle, it
outputs a pixel from its own memory. Everywhere else, it passes the radio's pixel through.

```
radio video ──► [deserialise*] ──► pixel pipeline ──► [serialise*] ──► panel
                                     │   ▲
                       x/y counters ─┘   │ sprite memory + palette (BRAM)
                                         │
                Pi ──SPI──► registers ───┘      (*LVDS only)
```

- **No frame buffer.** Pixels are replaced on the fly, so the delay is a few pixel clocks
  (nanoseconds). Factory video timing is untouched.
- **Pipeline:** delay DE, HSYNC and VSYNC by the same number of clocks as the pixel data, so
  everything stays aligned.
- **Counters:** x resets on the rising edge of DE (data enable); y resets on VSYNC. Panels run
  in either DE mode or HSYNC/VSYNC mode. The teardown and a logic analyzer will show which.

### Pixel clock and FPGA choice

Typical panel timings for this era are low:

| Panel | Pixel clock (approx.) |
|---|---|
| 400×234 | 6–8 MHz |
| 800×480 | 30–33 MHz |

Any modern FPGA handles that easily. The real constraint is **I/O pins**:

| Signals | Pins |
|---|---|
| 18-bit RGB (6:6:6, common on LVDS 3-pair panels) in + out | 36 |
| 24-bit RGB (8:8:8) in + out | 48 |
| Clock, DE, HSYNC, VSYNC, in + out | 8 |
| SPI to the Pi, IRQ | 5 |
| Pi video input (for the full switch, optional) | 22–28 |

So: **~50 pins for overlay only, ~80 if the FPGA also takes the Pi's video and replaces the
mux.**

Candidates (all have free tools):

| FPGA / board | I/O | Memory | Notes |
|---|---|---|---|
| Lattice iCE40 HX8K (TQ144) | ~107 | 16 KB BRAM | Fully open toolchain (Yosys, nextpnr, icestorm). No DSP blocks. |
| Lattice ECP5 (ULX3S, OrangeCrab, Colorlight boards) | Many | 50–200 KB BRAM, DSPs | Open toolchain (Project Trellis). Native LVDS-capable I/O. |
| Gowin GW2A (Tang Primer 20K) / GW1NR (Tang Nano 9K) | ~45–110 | BRAM + built-in PSRAM (Nano 9K) | Cheap, popular. Vendor tools free; open tools (Apicula) maturing. PSRAM allows a frame buffer later. |

The iCE40 UP5K (iCEBreaker) is popular but has too few I/O (~39) for pixels in and out.

**Recommendation:** an ECP5 board (for example a ULX3S) for development. It has enough of
everything, including LVDS. Move to a smaller part on a custom PCB once the design works.

### Per panel interface

- **Parallel RGB (TTL):** connect directly to FPGA I/O (3.3V; check the panel's levels). The
  simplest case.
- **LVDS (FPD-Link):** two ways:
  - **Converter chips:** an LVDS receiver (TI DS90CF386 type) turns the radio's LVDS into
    parallel RGB for the FPGA, and an LVDS transmitter (DS90C385 type) turns it back for the
    panel. Proven, and it makes the FPGA side identical to parallel RGB.
  - **Native:** ECP5 I/O can receive and send 7:1 LVDS directly with its DDR primitives. Fewer
    chips, but harder to get working.
  - Start with the converter chips.
- **Analog RGB:** no pixel clock to follow. Lock to HSYNC and VSYNC, generate the button's
  pixels with a resistor DAC, and switch R/G/B with a fast analog video switch inside the
  rectangle ("fast blanking", like old TV on-screen menus). Expect slightly wobbly edges
  unless the pixel timing is locked to HSYNC with a PLL. Acceptable for a button.

### Graphics

- **Sprite memory:** a 4-bit palette (16 colours) keeps it small:
  - 160×64 button = 5 KB
  - 800×40 full-width status strip = 16 KB
  - Several buttons or a strip fit in on-chip memory.
- **Palette:** 16 entries of RGB **plus alpha**. Alpha gives anti-aliased text and rounded
  corners that blend into the factory picture underneath:
  `out = a × sprite + (1 − a) × factory`, per channel.
  - With DSP blocks (ECP5): 3 multipliers per pixel, trivial at 33 MHz.
  - Without DSPs (iCE40 HX): use 4 alpha levels (0, ¼, ½, ¾, 1) with shifts and adds.
- **Layers:** 2–4 independent sprites, each with an enable, position (x, y), size and memory
  offset. For example, the "CarPlay" button plus a notification strip.
- **Double buffering:** the Pi writes into the back buffer; the FPGA swaps buffers at
  VSYNC. No tearing when updating.
- **Styling:** photograph the factory screens. Recreate the button shape, font and colours
  on the Pi (any graphics tool or a script), then reduce to the 16-colour + alpha palette
  and upload. Restyle at any time, without touching the FPGA design.

### Beyond a button

Since the Pi can upload new images at any time:

- **Notification strip:** "Incoming call: tap to answer", or the next turn from CarPlay
  navigation, shown over the factory screen while you stay in factory mode.
- **Status:** clock, now playing, phone battery.
- **Pressed state:** swap to a "pressed" image when the touch zone is hit.

With a frame buffer (external RAM, or the Tang Nano 9K's built-in PSRAM), the FPGA could
also take the **Pi's video**, re-time it to match the factory timing and blend whole regions:
for example, a CarPlay map in a window over the factory screen. Much more work. A stretch
goal only.

### The Pi interface (SPI registers)

| Register | Purpose |
|---|---|
| `CTRL` | Global enable, full switch to Pi video, buffer swap request |
| `LAYERn_POS`, `LAYERn_SIZE`, `LAYERn_ADDR`, `LAYERn_EN` | Per-layer position, size, memory offset, enable |
| `PALETTE[0..15]` | RGB + alpha |
| `MEM` window | Write sprite pixel data |
| `STATUS` | Detected resolution, frame counter, signal lock |

Plus an **IRQ line** at VSYNC. The Pi (or the ESP32) can talk SPI directly. Reading the
detected resolution back is a handy check that the FPGA sees the radio's video.

### Touch: the hard part

Drawing the button is the easy part. Making it tappable is harder: the factory controller
**also sees the tap** and will react to whatever factory control is underneath.

- **Best:** put the button over an area that's **dead on every factory screen**: a static
  title bar, a logo or an empty margin. The ESP32 detects touches there passively (option 2),
  and the factory UI ignores them.
- **Hide the factory UI under the button:** opaque sprites hide what's underneath visually,
  but not from the factory touch controller. Map the factory screens first to find a safe
  spot.
- **Full control (complex):** the ESP32 becomes the only touch controller and **emulates** a
  resistive panel towards the factory controller, using analog switches and DACs to
  reproduce the voltages a real touch would make. It then forwards touches outside the button
  and swallows touches on it. Possible, but a project of its own.

### Fail-safe

The FPGA is now in the factory video path, so a fault could blank the screen.

- **Power** from the radio side, so it's up whenever the radio is.
- **Configuration** loads from SPI flash in milliseconds, before the radio's picture appears.
- **Bypass:** a 2:1 switch (or relay, for analog or parallel RGB) that sends the radio's video
  straight to the panel unless the FPGA is configured and reports lock. For LVDS, use an LVDS
  2:1 mux IC. The FPGA's "configuration done" pin plus a lock signal drive the bypass.
- **Watchdog:** if the Pi stops updating, layers stay as they are (harmless) but the "full
  switch to Pi" falls back to factory, as before.

### Development steps

1. **Teardown:** panel part number and datasheet; interface, colour depth, timing mode.
   Capture the signals with the logic analyzer (parallel), or after an LVDS receiver chip.
2. **Pass-through:** FPGA board in the path, changing nothing. The panel must look identical.
   This proves timing, levels and signal integrity, and is the most important step.
3. **Solid rectangle** at a fixed position.
4. **Sprite from memory,** palette, then SPI upload from the Pi.
5. **Alpha blending,** layers, double buffering.
6. **Touch zone** (option 2) and the bypass.
7. **Optional:** take the Pi's video and replace the separate mux.
8. **Custom PCB:** FPGA, flash, LVDS chips (if needed), bypass and connectors. Sized to fit
   behind the radio.

### Effort and cost

- **Hardware:** a dev board is ~$20–100 (Tang Nano ~$20; ULX3S/ECP5 boards more). Add LVDS
  chips and a PCB later.
- **Skills:** Verilog or VHDL (or Amaranth/SpinalHDL), timing constraints, signal integrity.
  The pixel logic itself is small; most of the work is bring-up and debugging.
- **Time:** weeks to months, depending on experience and the panel interface. Plan it as a
  separate phase after the main CarPlay system works.

---

## Part 9: Chosen design: CarPlay icon on the SYNC screen (Pi capture)

**Decision:** the Pi captures the factory video (Part 7, option 4) and draws a CarPlay icon,
styled like the SYNC UI, **only while a SYNC screen is open**. Tapping it brings up the Pi's
screen (CarPlay, own pages).

### Detecting the SYNC screen

The capture chain gets its own copy of the radio's video (split, not cut), so **the Pi sees
every factory frame even while the mux shows the radio directly.** That allows detecting the
SYNC screen from the picture itself:

- **Template match:** compare a small, fixed region that only SYNC screens have (for example,
  the SYNC header or logo) against stored references. Normalised comparison handles small
  capture differences. Store references for **day and night** colours, and for each SYNC
  screen that should show the icon (phone, media, menus).
- **CAN as a pre-condition (optional):** require the active source to be SYNC (or a SYNC
  phone call) as well, to rule out false matches.
- **Cost:** checking a small region at 30 fps is negligible CPU.
- **Per-frame gating:** whenever the Pi composes a frame, it checks *that* frame before drawing
  the icon. The icon can then never appear over a non-SYNC screen, not even for one frame.

### Two ways to run the video path

| | A: Pi in the path only on SYNC screens | B: Pi in the path whenever it's running |
|---|---|---|
| Other factory screens | Direct, no delay | Through the Pi, 1–3 frames delay |
| Switching | Mux switches when SYNC opens and closes | Mux switches once, at boot |
| Visible effect | A possible **flicker or blank frame each time** the mux switches, as the panel resyncs | None after boot |
| Icon appears | After detection plus a mux switch (~50–100 ms) | Next frame after detection |

**A** is what you asked for: the Pi only touches the picture on SYNC screens. Make the mux
switch as clean as possible:
- The Pi's output uses **exactly the panel's native timing** (resolution, refresh, sync
  polarity).
- Switch during vertical blanking.
- Test on the real panel: some panels hide a switch completely, others flash.

If the flicker bothers you, switch to **B** in software (a config option). The hardware is
identical.

### Entering CarPlay

1. A SYNC screen is open, and the Pi is driving the panel with the icon drawn.
2. The touch switch stays on the **factory** controller, so the SYNC UI works normally. The
   ESP32 passively reads the touch lines (Part 7, option 2).
3. A tap in the icon's zone: the ESP32 tells the Pi, which switches what it renders from
   "factory + icon" to CarPlay. **No mux switch is needed,** because the Pi is already driving
   the panel, so the transition is instant and has no flicker.
4. The touch switch moves to the ESP32 (USB HID to the Pi) for CarPlay.
5. A "Factory" button (and a physical button) returns: the Pi shows the factory picture again,
   then hands back to the direct path (design A) when you leave the SYNC screen.

### Placing the icon

- Pick a spot that's **dead on every SYNC screen** you show it on: no factory control
  underneath. The factory controller still sees the tap, and nothing must happen there.
- Photograph each SYNC screen (day and night) to choose the spot and style the icon to
  match: shape, font, colours, any bevel or gloss.
- If no spot is dead on all of them, show the icon only on the SYNC screens where one is.

### Fail-safe (unchanged)

- Mux default: direct radio video. Pi off, booting or crashed: no icon, factory works as stock.
- Heartbeat watchdog on the ESP32: if the Pi stops, the mux and touch switch go back to factory.
- Detection only ever adds the icon. A missed detection just means no icon on that frame.

### Teardown tasks for this

- Screen interface and timing (decides the HDMI transmitter or converter and the split).
- Capture reference images of every SYNC screen through the capture chain.
- Measure the touch lines with the logic analyzer, for passive touch reading.


---

## Part 10: Interposer harness (intercepting the steering-wheel buttons)

### Idea

A plug-in harness between the car's connectors and the radio: the car's plugs go into it, and
it plugs into the radio. Every pin passes straight through, **except the ones we want**, which
are routed to the ESP32 first. No factory wires get cut, and removing it puts the car back to
stock.

```
car harness C240A/B ──► [ interposer ] ──► ACM (radio)
                            │
                            ├─ SWC1/SWC2 pairs ──► intercept board (ESP32)
                            ├─ battery, ignition, ground ──► power for the whole system
                            └─ MS-CAN (C240B 15/16) ──► CAN transceiver
```

### Steering-wheel buttons: intercept, not just tap

With the SWC lines going through the ESP32 **in series**, it decides what the radio sees:

- **Factory mode:** the press is passed on to the radio. Everything behaves as stock.
- **CarPlay mode:** the ESP32 can **swallow** a press and send it to the Pi instead. For example,
  Voice triggers Siri **without SYNC also starting its voice recognition**. That solves the
  catch from gap 3.
- **Synthetic presses:** the same output circuit can press Media for source switching (Part 1,
  gap 4). No separate optoMOS needed.

**Circuit, per SWC pair (SWC1, and SWC2 on SYNC cars):**

1. **Wheel side (input):** with the wheel disconnected from the radio, the ESP32 supplies its own
   reference (a precision pull-up from 3.3V, through protection) and measures the button
   resistance with its ADC. The manual's nominal steps (51.1, 68.1, 90.9, 124, 174, 604 Ω)
   are far apart, so decoding is easy. Confirm the real values with a meter.
2. **Radio side (output):** an **optoMOS + resistor per button** (6 per pair), plus the idle
   resistance. Switching one in presents exactly the resistance the real button would. optoMOS
   relays are floating and isolated, so the radio's SWC+/SWC− reference doesn't matter. Use
   this rather than a digital potentiometer, which is ground-referenced and voltage-limited.
3. **Idle state:** measure what the wheel side looks like with no button pressed (open, or a
   resistor), and always present that to the radio when nothing is pressed. That keeps the
   radio from seeing a fault or setting a DTC.
4. **Fail-safe bypass:** a relay (4PDT, or two DPDT) per board. **De-energised (normally
   closed), it connects the wheel straight to the radio,** exactly like stock. The ESP32
   energises it only when running, and drops it on a watchdog timeout or at key-off. A dead
   board means stock buttons.

**From the Maestro FO1 install guide (2008–2012 Escape):**
- The SYNC button line **SWI 2** is **Blue/Orange** (matches VME54 BU-OG, C240A 17). With the
  ignition and radio on, it measures **about 5V to ground** at idle and "will drop upon
  pressing the steering wheel voice, phone or OK button." So it's a ladder pulled up to ~5V and
  read against ground. The ESP32 input needs a divider (5V → 3.3V), referenced to chassis ground.
- On **non-nav SYNC** cars, SWI 2 runs from the wheel to the SYNC module. On **nav** cars (yours),
  the guide skips that step, which fits the workshop manual: there, SWI 2 goes to the ACM, and
  the ACM passes SYNC presses on over MS-CAN.
- The Maestro's separate steering-wheel cable is marked "not required" for the Escape. Its
  T-harness plugs into every factory radio connector, so it has access to the ladder pins
  directly, and it uses the MS-CAN data lines on the 16-pin plug (or OBD pins 3/11) and HS-CAN
  at the OBD port.

**Check before building:** with the radio unplugged, measure the wheel-side SWC− to chassis. If
SWC− is grounded somewhere, the input circuit has to be referenced to chassis ground. If it's
floating, it can be referenced to the ESP32.

### Bonus: one clean place for power and CAN

The same interposer gives the whole system its connections, with no splicing into the car:

| Pin | Use |
|---|---|
| C240A 1 (battery, 20 A F39) | Always-on regulator for the ESP32. Add your own inline fuse. |
| C240A 15 (start/run, 5 A F28) | Ignition sense only (through an optocoupler). Don't draw power from it: it's a 5 A circuit shared with the radio. |
| C240A 13 (ground) | System ground. Better: a separate heavy ground to chassis for the Pi's buck converter. |
| C240B 15/16 (MS-CAN) | CAN for both ESP32s, instead of the OBD splitter. |
| C240A 16–19 (SWC1, SWC2) | Through the intercept board. |
| C240B AUX pins | Available if the AUX fallback is ever needed. |

Power the Pi's main buck converter from its own fused feed (from C240A 1 or straight from the
battery), sized for 5 A at 5V, which is roughly 2.5 A at 12V. Not from the ignition pin.

### Building it

- **Radio side (male, to mate with the car's plugs):** the aftermarket harness from your
  Kenwood install (Maestro / Axxess type) plugs into the car's factory connectors, so it already
  has the right housings. Reuse it, or buy a second matching harness to cut up.
- **Car side (female, to mate with the radio):** a 24-pin and 16-pin factory pigtail cut from a
  junkyard Escape, Mariner or Tribute of the same years (or an eBay "Ford radio plug pigtail").
  Match the connector shape and keying against your radio.
- **Join** the two pin-for-pin with butt splices or solder plus heat shrink, breaking out only
  the wanted lines. Label everything. Your crimp kit handles the butt splices.
- **Verify** every pin with continuity checks (the Simpson works well for this, with nothing
  plugged in) before plugging into the radio.
- Use twisted pairs for SWC and CAN, and keep the breakout leads short. Put the intercept board
  and relays in a small box behind the radio.

### Order of work

1. Build the interposer as **pure pass-through** first, with the breakouts tapped but not
   intercepted. Check that the radio, SYNC and the buttons all work exactly as stock.
2. Use the taps: power the ESP32 and CAN from it, and **read** the buttons passively (high
   impedance) to learn the real voltages.
3. Add the intercept board with the bypass relay. Test pass-through mode, then swallowing and
   synthetic presses.

---

## Part 11: Phone management (autoconnect list and switching phones)

FastCarPlay reconnects to the last phone automatically, but has no way to edit the
autoconnect list or switch between wireless phones. This build needs both, so they're added
with a small FastCarPlay extension plus a **Phones** page in your own UI.

### What the dongle protocol offers

From the protocol definitions in FastCarPlay and carlinkit-cxx:

| Message / command | Direction | Use |
|---|---|---|
| `BluetoothPairedList` (message 0x12, FastCarPlay's `CMD_DEVICE_LIST`) | dongle → Pi | The dongle's list of paired phones |
| `DisconnectPhone` (message 0x0f) | Pi → dongle | Drop the current phone |
| `WifiConnect` (command 1002) | Pi → dongle | Start connecting. FastCarPlay sends this when `autoconnect = true` |
| `AutoConnectEnable` (1001) | Pi → dongle | Dongle-side autoconnect |
| `BtPairStart` (1011), `WifiPair` (1012) | Pi → dongle | Pairing mode for a new phone |
| `ScanningDevice`, `DeviceFound`, `DeviceNotFound`, `ConnectDeviceFailed` (1003–1006) | dongle → Pi | Connection progress |
| `BtConnected` / `BtDisconnected`, `WifiConnected` / `WifiDisconnected` (1007–1010) | dongle → Pi | Link state |

**Connecting to a specific phone and deleting a pairing:** FastCarPlay, carlinkit-cxx and
react-carplay/node-carplay don't implement either one. node-carplay only reads the paired list,
and only ever sends `wifiConnect`. The answer came from AutoKit, Carlinkit's own host app
(version 2025.03.19.1126), which is made for the CPC200-CCPM and CCPA. Its code is packed with Qihoo 360 Jiagu, so the APK on its own only
decompiles to the packer stub. The code was read from a runtime dump made on the owner's phone,
and only for the interoperability facts below.

**What AutoKit sends and receives (December 2026):**

| Message | Direction | Payload | What AutoKit uses it for |
|---|---|---|---|
| Type 17 (0x11) | Pi → dongle | Exactly 17 bytes: a phone's Bluetooth address as ASCII text, `AA:BB:CC:DD:EE:FF` | **Connect to this phone.** Sent when a phone is tapped in its device list |
| Type 18 (0x12) | Pi → dongle | The **whole paired list**: for each phone, the 17-character address, then its name, then `\n`. The list ends with one `0x00` byte | **Forget a phone.** On a long press, AutoKit deletes the entry from its copy of the list and sends the rest back. A list holding only `0x00` clears every pairing |
| Type 18 (0x12) | dongle → Pi | The same format, ending with `0x00` | The paired list (FastCarPlay's `CMD_DEVICE_LIST`) |
| Command 1013 (type 8, the usual command message) | Pi → dongle | (command only) | Ask which paired phones are **in range now**. Sent when the device list opens |
| Type 19 (0x13) | dongle → Pi | Addresses of the phones in range, separated by commas | Marks phones as "online" in the list |
| Type 25 (0x19) | dongle → Pi | JSON box info. `DevList` is an array of `{id, name, type}` for the paired phones. Other keys: `btName`, `ChannelList`, `productType` | A second source for the paired list |
| Type 10 (0x0a) | Pi → dongle | 17 bytes: the head unit's Bluetooth address | Not needed here |
| Type 12 (0x0c) | Pi → dongle | 4 bytes: Bluetooth PIN | Not needed here |

All of these use the normal 16-byte header: magic `0x55aa55aa` (or `0x55bb55bb` when encryption
is on), payload length, type, and the type XOR `0xffffffff`. The phone's address in the
type-17 and type-18 payloads is the same text the dongle reports in its own type-18 list, so the
Pi can copy it straight across.

**Still to confirm on the real dongle** (these are what the app sends, not yet tested):
- Type 17 starts a connection to that phone while another phone, or no phone, is connected. Is
  a `DisconnectPhone` needed first?
- The dongle accepts a rewritten type-18 list as a delete, and the phone really is gone after a
  power cycle. If not, block the phone on the Pi (see the fallback below).
- AutoKit is made for the CPC200-CCPM and CCPA, so these messages should match this dongle.
  Firmware updates could still change behaviour, so note the dongle's firmware version
  (type 204) with each test.
- Check with a `log-level = 6` dump and FastCarPlay's `decoder.py`, with two phones paired.

**Ground rules for AutoKit:**
- Get the APK from Carlinkit or your dongle's seller (or pull it from a device it's installed on
  with `adb`), not from third-party mirrors.
- Reverse engineering for interoperability with hardware you own is generally allowed (US DMCA
  §1201(f), EU Software Directive art. 6). The APK has no EULA or licence text, and Carlinkit's
  websites only have general store terms that don't mention the app.
- Document the **protocol facts** in this repo in your own words. **Don't commit the APK, dumps
  or any decompiled code.**

### Design: the Pi owns the autoconnect policy

Rather than relying on the dongle's internal list, the Pi keeps its own **ordered list** and
tells the dongle what to do.

- **Stored on the Pi:** each phone's name, address, priority order, and an "autoconnect"
  on/off flag.
- **FastCarPlay setting:** `autoconnect = false`, so the dongle doesn't just grab the last
  phone.
- **At start (and after a disconnect):** ask which phones are in range (command 1013, answer
  in type 19), then send type 17 for the highest-priority enabled phone that's in range. Use the
  `DeviceFound` / `DeviceNotFound` / `ConnectDeviceFailed` events to move on to the next one.
- **Wired always wins:** a phone plugged into the console port goes to the Carlinkit (Part 6)
  and takes over, whatever the list says.

### Phones page (own UI)

- List of paired phones, with the connected one marked.
- **Connect** a specific phone (switch): type 17 with its address, after `DisconnectPhone` if
  the dongle needs it. Phones in range are marked (command 1013).
- **Reorder** priority (drag, or up/down buttons) and toggle **autoconnect** per phone.
- **Forget** a phone: send the paired list back without it (type 18).
- **Pair new phone:** put the dongle in pairing mode, with on-screen instructions.
- Big buttons, usable without typing. Switching phones while driving should take one tap.

### Fallback if the dongle ignores type 17 or the type-18 rewrite

- **Switch:** disconnect the current phone (`DisconnectPhone`), and temporarily block it in
  the Pi's list for a minute or so. The dongle then picks up the next phone in range with
  Bluetooth on.
- **Autoconnect off for a phone:** the Pi disconnects it right away if it connects while
  disabled, so a passenger's phone doesn't take over.
- **Forget:** remove it from the Pi's list and block it, even if the dongle still has the
  pairing; delete the pairing on the phone itself if needed.

### Implementation

- **FastCarPlay extension (written, untested on a dongle):** a control socket (a Unix socket
  with JSON lines) next to the existing key pipe, on the `escape` branch of the fork
  ([Livinglive234/FastCarPlay](https://github.com/Livinglive234/FastCarPlay), protocol in its
  `docs/control-socket.md`). Enable with `control-socket-path`:
  - Commands: `status`, `list`, `inrange`, `connect <address>`, `disconnect`,
    `forget <address>`, `pair`, `scan`.
  - Events: paired list, phones in range, connection progress, connected phone (name, type:
    CarPlay or Android Auto, wired or wireless), dongle online/offline.
  - Autoconnect order is the glue service's job: set `autoconnect = false` and use `inrange`
    plus `connect`.
- Keep the change small and self-contained, so it's easy to rebase on new FastCarPlay
  versions. Offer it upstream: the author lists "switch between wireless devices" as planned.
- **Glue service on the Pi:** holds the ordered list, runs the autoconnect logic, and serves
  the Phones page.

### Tasks

1. Confirm the paired-list format with a protocol dump (two phones paired).
2. ~~Find the commands for connecting a specific device and deleting a pairing~~ (found in
   AutoKit: type 17 and a type-18 rewrite). Confirm they work on the CPC200-CCPA.
3. ~~Add the control socket to FastCarPlay~~ (done on the fork; test on the bench).
4. Build the Phones page and the autoconnect logic.
5. Test with two phones: priority order, switching, autoconnect off, forget, a new pairing, and
   a wired phone taking over.

