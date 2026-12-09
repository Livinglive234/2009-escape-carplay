# 2009 Escape Hybrid: CarPlay in the factory nav unit
## Would in theory work on any 2008-2012 Escape navigation unit, as long as internals aren't too sharply changed.

The goal here is to give my car an OEM+ look. I have a Kenwood radio installed in it now, and don't get me wrong it's super awesome, but I'd be lying if I said I didn't miss the original look of the car. So, this project focuses on creating a custom system within my factory head unit, based on a Raspberry Pi and using a Carlinkit CPC200-CCPA to get CarPlay and Android Auto working. Now of course once I had this idea, heavens knows it needed a bunch more built on top, so that's what this repo will hold. This is my planning for a full integration into the factory nav unit, along with all the interception logic to make this all seem factory, and the code for the system the Pi will run. This will likely only get bigger as the years go along and more goes into the car.

**DISCLAIMER:** I don't like being fake about things, so as you can see from the contributors list, and from the obviously AI written docs, this repo is, beyond this readme and other simple edits I may make to docs, entirely generated with artificial intelligence, Claude to be specific, and likely other models when my usage runs out. This is because I do not know anything about how this works from the software side of things, beyond how ESP32 modules and a Raspberry Pi function. The hardware is my forte, I do not know how to code (very well, anyways). And it is also very time consuming to write my ideas into well-versed docs, so I let the AI take that job for me as well. I do not claim any of the generated code here as my own.

**Status:** planning. Nothing has been opened or built yet. The FastCarPlay changes (two USB
fixes, a phone-management control socket and a lower-latency decoder setup) are on the fork's
`main` but untested on a dongle.

## Architecture

```
iPhone/Android --wireless or wired--> Carlinkit CPC200-CCPA --USB--> Raspberry Pi 5

Video
  factory radio video --+------------------------------> [ VIDEO MUX ] --> integrated panel
                        |                                     ^  (default: factory direct)
                        +--> to HDMI --> CSI capture --> Pi --+
                                         (factory frame + our button on SYNC screens,
                                          CarPlay, own pages)
Audio
  Pi --USB-C (emulated iPod)--> SYNC (APIM) --> ACM --> speakers   (radio on SYNC/USB source)

Inputs
  touch panel --> touch switch --> factory controller (default) | I/O node -> Pi (USB HID)
  steering wheel --> interposer --> I/O node (pass / swallow / synthesize) --> ACM
  MS-CAN <--> I/O node: ignition, active source, button messages
  ACM MS-CAN --> gateway (in the interposer) --> car: our text on the top display
  console USB port --> USB router --> SYNC (default) | Pi hub | Carlinkit (wired phone)
```

## Decisions

- **CarPlay host:** Carlinkit CPC200-CCPA (wired and wireless CarPlay and Android Auto) with
  [FastCarPlay](https://github.com/niellun/FastCarPlay) on a **Raspberry Pi 5, 4 GB**. Our
  changes are on the `main` branch of
  [Livinglive234/FastCarPlay](https://github.com/Livinglive234/FastCarPlay).
- **Phone management:** the Pi keeps the autoconnect order and can switch or forget wireless
  phones through FastCarPlay's control socket, using dongle messages found in Carlinkit's
  AutoKit app.
- **Audio:** through SYNC's USB port, with the Pi emulating an iPod
  ([ipod-gadget](https://github.com/oandrew/ipod-gadget)). The radio's AUX input is the
  fallback. A USB mic covers Siri and calls.
- **Video:** a mux defaults to the factory picture. On SYNC screens the Pi shows the captured
  factory picture with one extra button, labeled with the software's name and styled like any
  other SYNC button; tapping it opens the Pi's screens.
- **I/O node:** an ESP32-S3-DevKitC-1 (any variant with PSRAM; see plan §4) handles touch,
  the steering-wheel interposer, the video, touch and USB switches, ignition and Pi power, and
  MS-CAN.
- **Steering-wheel buttons:** an analog resistor ladder into the radio. A plug-in
  **interposer harness** puts the I/O node in series, so it can pass, swallow or synthesize
  presses (hold Voice for Siri / Google Assistant when a phone is connected, or for CarPlay /
  Android Auto pairing when none is; hold Seek− + Voice to open or leave the Pi's screens;
  automatic switching to the SYNC source), with a relay
  bypass to stock.
- **Console USB port:** a router sends it to SYNC (default), the Pi, or the Carlinkit for wired
  CarPlay.
- **Top display** (clock/compass/climate): an MS-CAN gateway in the interposer sits between the
  ACM and the car and swaps our text into the ACM's top-display frames while the Pi's screens
  are up; a relay joins the bus straight through when it's off.
- **CAN:** MS-CAN transmit where a feature needs it (the gateway, and the I/O node if a feature needs it), each with a hardware fallback to stock. Nothing on HS-CAN except OBD-port diagnostic requests.
- **Fail-safe everywhere:** every switch defaults to stock when unpowered, and a heartbeat
  watchdog returns them to stock if the Pi stops.
- The car currently has a Kenwood DMX957XR on an iDatalink Maestro (FO1). Keep it working until
  the factory radio goes back in.

## Open questions

The biggest unknowns, all listed with how to answer them in
[plan §15](docs/plan.md#15-open-questions):
- The panel's pin map and exact timing, and the touch drive voltage. (Found at the teardown:
  Toshiba LTA065B1D1F, 800x480 parallel RGB, 4-wire resistive touch.)
- Whether SYNC accepts the emulated iPod.
- The MS-CAN active-source message, and whether a Media press cycles sources.
- Whether the phone-management messages work on this dongle.

## Docs

- [docs/plan.md](docs/plan.md): system design, by subsystem
- [docs/pi-software.md](docs/pi-software.md): Pi software design (processes, state machine, links)
- [docs/build-checklist.md](docs/build-checklist.md): build steps in order
- [docs/shopping-list.md](docs/shopping-list.md): parts and tools, with a wishlist
- [docs/connectors.md](docs/connectors.md): factory connector pinouts
- [docs/hardware.md](docs/hardware.md): radio identification, harness and dongle notes
- [docs/alternatives.md](docs/alternatives.md): options considered and set aside
- [docs/future.md](docs/future.md): for later (rear camera, ham radio, wireless scanner)
- [docs/links.md](docs/links.md): references
- [docs/service-manual/README.md](docs/service-manual/README.md): index of the local Ford
  workshop manual pages (content gitignored)

## Conventions

American English and US units everywhere (code, screens, docs, comments): tire, color, center;
mph, °F, psi, inches and feet. English names only (the 3D model's French material names are
translated). Metric appears only where a raw protocol value is explained.

## License

MIT, see [LICENSE](LICENSE): use, change and redistribute freely, keeping the copyright notice (credit to livinggg). Covers this repository only; the FastCarPlay and ipod forks keep their own upstream licenses, and the 3D car models are not included.
