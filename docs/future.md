# For later

Ideas that are planned but not part of the current build. The current design leaves room for
each of them; nothing here needs to be bought or wired yet.

## Rear camera on the screen

An always-on rear camera (already in the car) shown on the integrated screen.

**Check first, during the radio teardown:** whether the factory nav radio has a camera video
input. Some Ford nav radios of this era do. If it has one, the radio shows the camera itself,
the video mux just passes the factory picture through (plan Part 2, "Reverse"), and nothing
else is needed.

**Otherwise, through the Pi:**
- **Video in:** if the camera puts out standard composite (analog NTSC) video, a USB analog
  capture stick is the simplest input. The Pi 5's second camera connector is the other option
  (the first is used by the factory-video capture board).
- **Showing it:** a camera page in your own UI, full screen. Pick when it shows: on demand
  from a button, automatically in reverse, or both.
- **Reverse trigger:** the ESP32 already has an input reserved for reverse sense (optocoupler
  on the reverse wire, to confirm on the factory harness), or the reverse state from MS-CAN.
- **Limit:** the Pi takes several seconds to boot, so the camera through the Pi isn't there
  right after key-on. A camera input on the factory radio, or a direct path through the video
  mux, avoids that.

**Keep free in the current build:** the Pi 5's second camera connector or one USB port (on
the powered hub), and the ESP32's reverse-sense input.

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
- **USB:** GPS plus the rig interface means a **powered USB hub** (the Pi's 4 ports are
  already used).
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
