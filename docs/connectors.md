# Factory connector pinouts (2009 Escape Hybrid, with navigation)

Source: Ford workshop manual as mirrored on charm.li (2009 Escape 4WD L4-2.5L
Hybrid, "Accessories and Optional Equipment / Navigation System" and
"Diagrams / Connector Views"). Transcribed by hand from the connector-view
images; double-check against the car before probing. Pin numbers are as shown in
the face view of each connector.

## System layout (per manual)

The navigation system is three modules, not one:

- **ACM** (Audio Control Module): the radio/nav box. Connectors C240A (24-pin),
  C240B (16-pin), C240C (8-pin).
- **FDIM** (Front Display Interface Module): connector C2123 (12-pin).
- **FCIM** (Front Control Interface Module): connector C2402 (4-pin).

FDIM and FCIM each have only power, ground and MS-CAN pins. Their connectors
carry no video pins, so the ACM-to-display video link is not on these
connectors. Open question: is the FDIM mechanically joined to the ACM, with the
link internal or on another cable?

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
| 16, 19 | RME24 (BU-WH) | "Switch, redundant audio" (steering wheel audio switch) |
| 17 | VME54 (BU-OG) | Switch, redundant audio |
| 18 | VME14 (GY-YE) | Switch, redundant audio |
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

- **MS-CAN** is on C240B pins 15/16 (also FDIM 4/5 and FCIM 3/4): the place to
  tap passively for steering-wheel and state messages.
- **SYNC audio** reaches the ACM as analog differential pairs (C240B 1/2, 9/10).
- **An AUX jack** is wired to the ACM (C240B 3, 6, 7, 8, probably 14). That is
  the natural place to feed the Pi's audio, no extra mux needed.
- **Steering-wheel audio switches** appear to go directly to the ACM (C240A
  16-19), not only over CAN. Verify which buttons.
- **No video pins** on any of these connectors.
