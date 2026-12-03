# 2009 Escape Hybrid: CarPlay in the factory nav unit

Goal: keep the factory look (integrated nav radio and panel) and add wireless
CarPlay by putting a Raspberry Pi and a Carlinkit dongle behind the radio, with
a video mux that swaps the panel feed between the factory output and CarPlay.

Status: planning. Nothing has been opened, bought or built yet.

## Architecture

```
iPhone --wireless--> Carlinkit CPC200-CCPA --USB--> Raspberry Pi (react-carplay)
                                                       |
                                       HDMI -> scaler (panel native timing)
                                                       |
factory radio board --video--> [ MUX ] --video--> integrated LCD panel
                                  ^
                               trigger (button, CAN steering-wheel button,
                                        or touch gesture)

touch panel lines --> (split) --> factory controller / own controller -> Pi (USB HID)
Pi audio ----------> radio source input (SYNC / aux)
steering-wheel switches (analog resistor ladder) --> ADC --> Pi
MS-CAN (receive only, optional) --> Pi: ignition and state
```

## Decisions so far

- CarPlay host: Carlinkit **CPC200-CCPA** (or CCPM) plus `react-carplay`
  (node-carplay) on the Pi. The dongle must be the type that makes the head unit
  a CarPlay host. Wired-to-wireless converters do not work.
- Not using DiPlay or a port of it: it relies on an accessory identity extracted
  from third-party firmware. Not going down that path.
- CAN stays **receive-only** unless there is a specific reason to transmit.
- Steering-wheel buttons are an analog resistor ladder, per the workshop manual
  (see docs/connectors.md), so they are read with an ADC, not over CAN.
- Car currently has a Kenwood DMX957XR with an iDatalink Maestro. The factory
  radio is the target; keep the Kenwood setup working until the swap.

## Open questions

- Factory radio is 9L8T-18K931-BC (NA6W-4202BF); see [docs/hardware.md](docs/hardware.md).
  Still need the LCD panel part number (read inside the unit).
- Panel interface: analog RGB, parallel RGB, or LVDS; resolution; timing.
- Touch panel type (likely 4-wire resistive) and where its lines can be tapped.
- (Answered) SYNC audio is analog into the ACM on C240B 1/2 and 9/10; an AUX jack
  is also wired to the ACM. See docs/connectors.md.
- Whether to keep the SYNC USB port for media or redirect it to the Pi.
- Trigger for CarPlay mode: physical button first, then a steering-wheel button
  via the analog ladder (CAN not needed).

## Docs

- [docs/plan.md](docs/plan.md): full system design (supersedes parts of this README where they differ)
- [docs/shopping-list.md](docs/shopping-list.md): parts and tools by phase
- [docs/build-checklist.md](docs/build-checklist.md): staged build plan
- [docs/connectors.md](docs/connectors.md): factory connector pinouts
- [docs/hardware.md](docs/hardware.md): radio identification and research notes
- [docs/service-manual/README.md](docs/service-manual/README.md): index of the local Ford workshop manual pages (content gitignored)
- [docs/links.md](docs/links.md): references
