# Hardware notes

## Factory radio (from the rear label)

- Ford part number: 9L8T-18K931-BC
- Model number: NA6W-4202BF
- Made in Japan; navigation unit with a built-in satellite radio module
  (label shows separate audio and data IDs)
- Serial number intentionally not recorded here

A web search found no listing for this exact part. Related units sharing the
18K931 base and NA6W prefix:

- 9A1T-18K931-BC / NA6W-4221WC (2009 Lincoln MKX navigation radio)
- 8L8T-18K931-AC (2008 Escape/Mariner 6-disc navigation radio)

Owner's belief (unverified): these look the same on the front as the
9L8T-18K931-BC, so they may be the same unit across Ford/Lincoln/Mercury.
Treat notes for these part numbers as likely but not confirmed to apply; check
the internals (panel number, connector layout) before relying on them.

## Still to find (inside the unit)

- LCD panel part number, interface, resolution, timing
- Touch controller / touch lines
- Rear connector pinout (power, speakers, CAN, SYNC audio, any aux/video)
- Maker of the unit (label does not say)

## Research notes (web search, unverified)

No true teardown or service manual found for 9L8T-18K931 / NA6W-4202BF. Leads:

- Listings for the 8L8T-18K931-AC/AD/AE family cite a Pioneer-style model code
  (AVIC-XD1207ZF) on at least one -AE unit. Unconfirmed for the -BC; the rear
  label does not name the maker.
- A 6.5 inch **resistive** touch digitizer is sold separately for the 8L8T-18K931
  -AD/AE/AF units (glass and LCD are separate parts). Matches the "4-wire
  resistive" guess; confirm on our unit.
- The front control panel is a separate assembly (8L8T-18A802-AKW listed for the
  2008 Escape/Mariner).
- A generic Ford video-interface manual describes a 4-pin LVDS link between radio
  and monitor on Focus/Edge/Fusion. That is a different generation and a separate
  monitor; do not assume it applies to our integrated panel.
- An Escape Hybrid owner thread ("can you send video to nav screen?") reportedly
  found no video-input pins on the rear connector. The page would not load for
  me (login/JS-gated), so this is second-hand. Read it manually if possible:
  https://electricvehicleforums.com/forums/ford-escape-hybrid-26/can-you-send-video-nav-screen-19663-printthread/
- Axxess AX-FD1 / AX-ADFD100 kits list the 2008-2012 Escape; these are radio
  replacement interfaces, not video injection.
- Ford Edge and Lincoln MKX radios look alike but are not interchangeable
  (feature programming differs).

## Rear connector (owner: same as other 2008-2012 Escapes)

- Axxess SYNC-retention guides (AFSI-02 etc.) mention Ford 24-pin and 16-pin
  factory connectors, consistent with a shared Escape-era harness.
- Those guides also describe RCA outputs for RSE/SYNC/SAT that go to an
  aftermarket radio's AUX input, i.e. SYNC audio is analog line level.
- No pin-by-pin factory pinout found online. Best sources: the Axxess install
  PDFs (e.g. ax-fd1, ax-adfd01) and a Ford service manual wiring section.
  Verify against the real harness before probing or splicing.

## Harness wire functions (from Axxess AX-FD1 / AXDI-FD1 install guides)

These list the *adapter-side* wire colors by function, not factory pin numbers.
Factory side is a 24-pin and a 16-pin plug (12-pin used for the SWC harness).

- Power: Black ground, Yellow battery, Red accessory, Blue power antenna, Orange
  illumination. The interface supplies accessory power and retained accessory
  power itself, so the radio depends on the CAN data interface for some of this.
- Speakers (4 channels, +/-): Gray RF, White LF, Green LR, Purple RR (each with a
  /Black negative).
- Nav outputs (nav radios only): Blue/Pink VSS, Green/Purple reverse, Light Green
  parking brake.
- Amp turn-on: Blue/White (Sony/THX and amplified systems). Sub/center via a
  separate 8-pin harness.
- SWC: pre-wired 12-pin harness for the ASWC. Gray/Red is the SYNC/Bluetooth
  related wire (cut if no SYNC).
- Interfaces tie into the vehicle CAN bus; the guides do not name the CAN pins.

Sources: ax-fd1-installation-instructions.pdf (carid.com),
INSTAXDI-FD1.pdf (metra-static.s3.amazonaws.com).

Not yet found: factory connector pin numbers and the CAN pin positions. Best
bets: Ford workshop manual wiring diagrams (radio connector, 2009 Escape /
Escape Hybrid), the12volt.com vehicle wiring database, Scosche FD1361 guide
(PDF would not parse here).
