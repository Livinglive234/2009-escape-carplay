# Hardware notes

What's known about the factory radio and the car's wiring, and where it came from. Connector
pinouts are in [connectors.md](connectors.md).

## Factory radio

From the rear label:
- Ford part number **9L8T-18K931-BC**, model number **NA6W-4202BF**
- Made in Japan; navigation unit with a built-in satellite radio module (separate audio and
  data IDs on the label)
- The label doesn't name the maker. Serial number intentionally not recorded here.

No listing was found for this exact part. Related units with the same 18K931 base and NA6W
prefix:
- 9A1T-18K931-BC / NA6W-4221WC (2009 Lincoln MKX navigation radio)
- 8L8T-18K931-AC (2008 Escape/Mariner 6-disc navigation radio)

These look the same from the front, so they may be the same unit across Ford, Lincoln and
Mercury. Treat notes for them as likely, not confirmed; check the internals (panel number,
connector layout) before relying on them. Ford Edge and Lincoln MKX radios look alike but are
not interchangeable (feature programming differs).

**Found inside the unit (teardown, plan §5):** made by **Xanavi** (Hitachi), display board
NA6W-4200 "LCV6F-8" with a Toshiba TC90A96BFG display controller; LCD **Toshiba Matsushita
LTA065B1D1F** (6.5", CCFL), 800x480 parallel RGB666 at 60 Hz from its documented siblings;
touch **4-wire resistive** (4-pin tail). **Still to find:** the panel's pin map and exact
timing, the touch drive voltage.

## Research leads (unverified)

No teardown or service manual for this exact unit was found. Leads:
- Listings for the 8L8T-18K931-AC/AD/AE family cite a Pioneer-style model code
  (AVIC-XD1207ZF) on at least one -AE unit. Unconfirmed for the -BC.
- A 6.5" **resistive** touch digitizer is sold separately for the 8L8T-18K931-AD/AE/AF units
  (glass and LCD are separate parts), which matches the 4-wire resistive assumption.
- The front control panel is a separate assembly (8L8T-18A802-AKW for the 2008
  Escape/Mariner).
- A generic Ford video-interface manual describes a 4-pin LVDS link between radio and monitor
  on Focus/Edge/Fusion. Different generation and a separate monitor: don't assume it applies to
  this integrated panel.
- An Escape Hybrid owner thread reportedly found no video-input pins on the rear connector
  (consistent with the manual). Thread:
  https://electricvehicleforums.com/forums/ford-escape-hybrid-26/can-you-send-video-nav-screen-19663-printthread/
- Axxess AX-FD1 / AX-ADFD100 kits for the 2008–2012 Escape are radio replacement interfaces,
  not video injection.

## Aftermarket harness notes (Axxess AX-FD1 / AXDI-FD1 guides)

Adapter-side wire colors by function (not factory pin numbers). The factory side is a 24-pin
and a 16-pin plug.
- **Power:** Black ground, Yellow battery, Red accessory, Blue power antenna, Orange
  illumination. The interface supplies accessory and retained accessory power itself, via the
  CAN data interface.
- **Speakers:** Gray RF, White LF, Green LR, Purple RR (each with a /Black negative).
- **Nav outputs (nav radios):** Blue/Pink VSS, Green/Purple reverse, Light Green parking brake.
- **Amp turn-on:** Blue/White (Sony/THX and amplified systems); sub/center on a separate 8-pin
  harness.
- **SWC:** pre-wired 12-pin harness for the steering-wheel interface; Gray/Red is the
  SYNC/Bluetooth-related wire.
- Axxess SYNC-retention guides (AFSI-02 and others) route SYNC audio as analog line level to an
  aftermarket radio's AUX input.

Sources: ax-fd1-installation-instructions.pdf (carid.com), INSTAXDI-FD1.pdf
(metra-static.s3.amazonaws.com).

## iDatalink Maestro FO1 install guide (2008–2012 Escape)

From ADS-RR(SR)-FOR01-DS-IG-EN (2019). The car currently has a Kenwood DMX957XR on this
harness.
- "Retains steering wheel controls, SYNC voice commands, SYNC Bluetooth and more." The separate
  steering-wheel cable is marked "not required" for the Escape; the FO1 T-harness plugs into
  all the factory radio connectors, so it reaches the ladder pins directly.
- The SYNC button line **SWI 2** is **Blue/Orange** (matches VME54 BU-OG, C240A 17). With the
  ignition and radio on it reads **about 5V to ground**, and "will drop upon pressing the
  steering wheel voice, phone or OK button."
- On non-nav SYNC cars, SWI 2 runs from the wheel to the SYNC module and the Maestro cuts in
  there. For nav radios the guide skips that step, consistent with the manual (SWI 2 goes to
  the ACM on nav cars).
- Data: MS-CAN on the 16-pin plug (or OBD pins 3 Gray/Orange and 11 Violet/Orange); HS-CAN at
  OBD pins 6 and 14.

## Carlinkit dongle

- CPC200-CCPA, USB vendor `0x1314`, product `0x1520` (some revisions `0x1521`). Supports wired
  and wireless CarPlay and Android Auto.
- A composite USB device: interface 0 is the data pipe; interface 1 is a small mass-storage
  volume.
- Carlinkit's own host app, AutoKit, is made for the CPC200-CCPM and CCPA. The phone-management
  messages found in it are in [plan.md §10](plan.md#10-phone-management).
- Which port takes a wired phone: still to check.
