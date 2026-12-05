# For later

Ideas that are planned but not part of the current build. The current design leaves room for
each of them; nothing here needs to be bought or wired yet.

## Rear camera on the screen

The car has an always-on rear camera (composite video) that feeds a mirror display through a
powered splitter already in the car. The goal is a **Camera** button on the Pi's home screen
that shows it on the integrated screen. The factory nav radio has no camera input, so the
camera goes through the Pi.

- **Video in:** the splitter's spare output into a USB composite capture stick on the Pi.
- **Camera page:** built (the `reverse` page): a tap on the rear plate of the Car page opens it
  at any time; Back closes it. **Reverse trigger:** reverse engaged while the Car page is open
  opens it (on other screens nothing happens); opened by reverse, it closes when reverse is
  released, otherwise it stays until Back. The view spins to the car's front, flies through and
  out the back, then the camera fades in (~1.75 s), and reverses the same way. No guide lines
  (the camera draws its own). No steering-wheel mapping.
- **Still to do:** a real capture stick (untested; the sim shows "No rear camera"), the reverse
  signal from CAN (§14 open questions; fakes only until then), and a Camera button on Home.
- **Limit:** only available once the Pi has booted. The mirror covers the rest.

**Keep free in the current build:** one port on the powered hub.

## Ham radio: programming channels on the fly

A mobile rig controlled by the Pi over its CAT (computer control) port, with a radio page in
your own UI: pick a repeater or frequency and the Pi sets it right away. No cloning cable, no
laptop.

**Two ways to "program":**
- **Live tuning (preferred):** set frequency, offset, CTCSS/DCS tone and power over CAT while
  the radio stays in normal use. [Hamlib](https://hamlib.github.io/) (`rigctld`) supports
  this for many rigs.
- **Writing memory channels:** some rigs accept memory writes over CAT (Kenwood and Icom
  generally document commands for this). Others only allow programming by cloning (CHIRP or
  the maker's software), which takes the radio out of use while it runs. Fine for a nightly
  sync, not while driving.

**Choose the radio by its CAT support.** Before buying, check the Hamlib rig list and the
radio's CAT command reference for frequency, offset, tone and memory-write commands. Some
popular mobiles have limited or no CAT control.

**What the Pi adds:**
- **Repeater page:** an offline repeater list (for example a RepeaterBook export) plus a USB
  GPS gives "nearest repeaters". Tap one to tune it.
- **APRS (optional):** [Direwolf](https://github.com/wb2osz/direwolf) as a software TNC, using
  the rig's data port and the GPS for position beacons. Messages could show on the message
  center through the cluster node.
- **Rig audio through the car speakers (optional):** a USB sound card on the rig's audio lines,
  mixed into the SYNC iPod stream by PipeWire. Only heard on the SYNC/USB source, like
  CarPlay.
- One USB device can give the Pi both CAT and audio (a Digirig-type interface).
- Keep transmit on the rig's own mic and PTT at first.

**Hardware impact:**
- **USB:** the GPS and the rig interface go on the powered hub (two more ports).
- **Load:** Hamlib, Direwolf and a UI page are light; the Pi 5 4 GB is still fine.
- **Power:** feed the rig from the 12V battery with its own fused leads, not through the radio
  harness or the Pi's buck converter.

**RF: plan for it from the start.** A 25–50 W transmitter in the cabin will find every weak
spot in the rest of the build:
- **RF getting in:** CAN taps, steering-wheel lines, touch lines and USB cables can pick up RF.
  Use twisted pair, shielded cables, ferrite chokes, and the TVS and filtering already planned
  on every car-facing input.
- **Noise from the Pi side:** the Pi 5, the buck converters and the dongle make RF noise that
  can desensitise VHF/UHF reception. Use a metal (or shielded) enclosure, ferrites on power
  and USB leads, and quiet buck converters.
- **Antenna:** roof-mounted, with the coax routed away from the radio harness and the hybrid
  system's wiring.
- **Test:** transmit at full power on each band while watching the CAN logs, the cluster, the
  touch and the steering-wheel buttons. Do this before closing the dash.

**Rules:**
- Transmitting needs an amateur licence (in the US, Technician or higher).
- Check your state's laws on mobile radio use while driving. Keep the radio page simple while
  moving: big buttons, the repeater list, minimal typing.

## Wireless awareness: passive Wi-Fi/BLE scanner

Similar in spirit to SØPHIA (an Android app): listen to nearby Wi-Fi and Bluetooth LE
broadcasts and flag ones that match watch rules, for example equipment used by licence-plate
cameras. **Receive only:** never jam, connect to or interfere with any device.

- **Sensor:** a spare ESP32-S3 (from the 3-pack), separate from the I/O node so heavy scanning
  can't delay touch or button handling. Promiscuous Wi-Fi + BLE scan; matches go to the Pi over
  USB serial.
- **Rules:** a file of signatures (MAC prefixes/OUIs, SSID and BLE name patterns,
  manufacturer data), muting per rule. Seed from open projects such as flock-you (ESP32);
  check them before relying on them.
- **Known locations:** optional offline copy of the DeFlock map, with GPS (the shared roof antenna, see plan §3; receiver on
  the Pi), to warn ahead of cameras that don't broadcast.
- **Alerts:** short chime plus a small banner over whatever is on screen; optionally a line on
  the cluster text. A full radar/list page only when parked.
- **Log:** time, GPS position, signal strength and matched rule, exportable as CSV/JSON.
- **Limits:** a match is a hint, not proof; many devices don't broadcast. Expect misses and
  false alarms.

**Keep free in the current build:** one USB port on the powered hub (and one more for a GPS
receiver if not already added).

## Cluster messages

A separate project: patch the cluster firmware to show text received on a custom CAN ID, with
the Pi supplying the text (Pi → USB → cluster node → MS-CAN → cluster). Glue would gain a
`cluster` link (`text` {text, priority, timeout}).

- **Separate node:** a **XIAO ESP32S3** with its own SN65HVD230. The I/O node only reads.
  The cluster node's firmware only ever sends the one custom ID, rate-limited (at most ~10
  frames/s), with a physical jumper on its TX line to cut transmit in hardware.
- **Bus:** MS-CAN if the cluster listens there (check diagram set 14). Avoid HS-CAN.
- **Picking the ID:** log every ID over long drives (startup, shutdown, all hybrid modes) and
  choose one that never appears, with a high number (low priority).
- **Format:** longer text split into frames with a sequence number, plus a timeout so the
  cluster drops the text if the Pi stops refreshing it. The cluster's own warnings always win
  (enforced in the cluster firmware).
- **Pi side:** the node is a USB serial port; the Pi sends text, priority and timeout.
- **Bench:** 1–2 junkyard clusters with the same part number. Back up flash and EEPROM before
  any change (CH341A with a SOIC clip for 24Cxx/93Cxx; the MCU's programmer once the chip is
  identified).

**To do then:** which bus the cluster listens on (diagram set 14, prefer MS-CAN); pick an
unused, low-priority ID from the long-drive logs; back up a junkyard cluster's flash and
EEPROM before any change; cluster node with one ID, rate-limited, hardware TX cut-off; cluster
firmware where its own warnings always override and text times out without refresh.

**Parts:** Seeed XIAO ESP32S3 (or Waveshare ESP32-S3-Zero) with an SN65HVD230 from the pack;
1–2 junkyard clusters with the same part number; CH341A programmer with a SOIC clip
(24Cxx/93Cxx), and the MCU's own programmer.
