# Factory connector pinouts (2009 Escape Hybrid, with navigation)

Source: Ford workshop manual as mirrored on charm.li (2009 Escape 4WD L4-2.5L
Hybrid, "Accessories and Optional Equipment / Navigation System" and
"Diagrams / Connector Views"). Transcribed by hand from the connector-view
images; double-check against the car before probing. Pin numbers are as shown in
the face view of each connector.

## System layout (per manual)

- **ACM** (Audio Control Module): the radio/nav box. Connectors C240A (24-pin),
  C240B (16-pin), C240C (8-pin). The manual has a pinpoint test for the ACM's
  own touchscreen display, so on nav cars the display looks integrated in the
  ACM (consistent with "one part").
- **FDIM** (Front Display Interface Module, C2123, 12-pin) and **FCIM** (Front
  Control Interface Module, C2402, 4-pin) appear in the manual's diagrams
  inside a "Without Navigation" group, so they most likely belong to the
  non-nav radios. Listed below for reference; probably not on this car.
  Correction: an earlier version of this file called them part of the nav
  system.

Neither the FDIM nor FCIM connector carries any video pins, and none of the ACM
connectors do either.

## ACM C240A (24-pin, grey)

| Pin | Circuit | Function |
|-----|---------|----------|
| 1 | SBP39 (WH-RD) | Fused battery, 20A F39, hot at all times |
| 3 | DME07 (-) | Audio shield/drain, front |
| 7 | CME27 (YE-VT) | Amp enable / clipping |
| 8 | VME07 (WH) | Speaker left front + |
| 21 | RME07 (WH-BN) | Speaker left front - |
| 9 | VME09 (WH-GN) | Speaker left rear + |
| 22 | RME09 (BN-YE) | Speaker left rear - |
| 10 | VME12 (BN-WH) | Speaker right rear + |
| 23 | RME12 (BN-BU) | Speaker right rear - |
| 11 | VME10 (WH-VT) | Speaker right front + |
| 12 | RME10 (WH-OG) | Speaker right front - |
| 13 | GD115 (BK-GY) | Ground |
| 15 | CBP28 (GY-VT) | Fused, 5A F28, hot in start/run |
| 18 | VME14 (GY-YE) | Steering wheel switch 1 + (SWC1+) |
| 19 | RME14 (BN-GN) | Steering wheel switch 1 - (SWC1-) |
| 16 | RME54 (WH-VT) | Steering wheel switch 2 - (SWC2-), with SYNC |
| 17 | VME54 (BU-OG) | Steering wheel switch 2 + (SWC2+), with SYNC |
| 24 | DME09 (-) | Audio shield/drain, rear |

Pins 2, 4, 5, 6, 14, 20 not used. Amplified (premium audio) cars use different
wire gauges on the speaker pins; same pin positions.

## ACM C240B (16-pin, grey)

| Pin | Circuit | Function |
|-----|---------|----------|
| 1 | VME52 (BU) | APIM (SYNC) audio left |
| 2 | RME52 (GY-OG) | APIM audio left (return) |
| 9 | VME53 (VT-GN) | APIM audio right |
| 10 | RME53 (BN-WH) | APIM audio right (return) |
| 3 | DME45 | External AUX jack shield |
| 6 | VME46 (BU-GN) | AUX jack right + |
| 7 | VME45 (BU) | AUX jack left + |
| 8 | RME45 (YE-GN) | AUX jack left - |
| 14 | RME46 (WH-GN) | Listed as SDARS right in the table; wiring diagram shows it as the AUX jack right return. Verify. |
| 4 | VMN14 (WH-VT) | Navigation audio out (mono) |
| 5 | RMN14 (GY-BN) | Navigation audio out (mono) |
| 11 | VMN01 (BU-BN) | Navigation microphone out |
| 12 | RMN01 (GN) | Navigation microphone out |
| 15 | VDB06 (GY-OG) | MS-CAN high |
| 16 | VDB07 (VT-OG) | MS-CAN low |

Early production cars use pins 1, 2, 9, 10 (and 14) for satellite radio audio
instead of APIM audio. Pin 13 not used.

## ACM C240C (8-pin, grey)

| Pin | Circuit | Function |
|-----|---------|----------|
| 1 | VME22 (VT-GN) | Subwoofer/amplifier audio + |
| 2 | RME22 (GN-WH) | Subwoofer/amplifier audio - |
| 3 | DME22 | Subwoofer/amplifier audio shield |
| 4 | SME23 (VT-RD) | Subwoofer/amplifier enable |

## FDIM C2123 (12-pin, grey)

| Pin | Circuit | Function |
|-----|---------|----------|
| 4 | VDB06 (GY-OG) | MS-CAN high |
| 5 | VDB07 (VT-OG) | MS-CAN low |
| 8 | GD114 (BK-BU) | Ground |
| 12 | SBP14 (BN-RD) | Fused battery, fuse 14 |

## FCIM C2402 (4-pin, black)

| Pin | Circuit | Function |
|-----|---------|----------|
| 1 | SBP14 (BN-RD) | Fused battery, fuse 14 |
| 2 | GD115 (BK-GY) | Ground |
| 3 | VDB06 (GY-OG) | MS-CAN high |
| 4 | VDB07 (VT-OG) | MS-CAN low |

## What this means for the build

- **MS-CAN** is on C240B pins 15/16 (also OBD pins 3/11): tapped through the
  interposer harness (or an OBD splitter for early logging), listen-only, for
  ignition, active source and the button messages the ACM sends to SYNC.
- **SYNC audio** reaches the ACM as analog differential pairs (C240B 1/2, 9/10).
- **An AUX jack** is wired to the ACM (C240B 3, 6, 7, 8, probably 14). This is
  now the **fallback** audio input; the plan feeds the Pi's audio in through
  SYNC's USB port as an emulated iPod (see [plan.md](plan.md), Part 3).
- **Steering-wheel buttons are analog, not CAN.** The wiring diagram shows a
  resistor ladder: each button puts a different resistance on the line
  (nominal 51.1, 68.1, 90.9, 124, 174, 604 ohm steps) read by the ACM on C240A
  18/19 (SWC1) and 16/17 (SWC2, SYNC cars). Buttons on the SYNC wheel: Vol-,
  Vol+, Seek+, Seek-, Media/Voice, Send/End. To read them from the Pi, tap
  those lines with an ADC and decode the ladder; no CAN needed. (Which pin pair
  carries which buttons is not clear from the diagram; measure on the car.)
  The Maestro FO1 guide shows SWI 2 (Blue/Orange, the SYNC buttons) idling at
  about 5 V to ground and dropping on a press.
- **No video pins** on any of these connectors.
- **Plan for buttons:** a plug-in interposer harness between C240A and the ACM
  puts the ESP32 in series with both ladders, so it can pass presses through,
  swallow them (for CarPlay) or synthesize them (Media for source switching),
  with a relay bypass to stock. The same interposer provides battery, ignition
  sense, ground and MS-CAN. See [plan.md](plan.md), Part 10.
