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
