# Build checklist

The build in order. Each step links to the design in [plan.md](plan.md); parts are in
[shopping-list.md](shopping-list.md). Steps 1–3 can all happen with the Kenwood still
installed (except the SYNC iPod test, which needs SYNC audio reaching the speakers).

## 0. Safety
- [ ] Disconnect the 12V battery and wait a few minutes before unplugging the radio.
- [ ] The factory radio is only ever powered in the car, never on the bench.
- [ ] Nothing here touches the hybrid high-voltage system. Never transmit on HS-CAN.
- [ ] Never tap wiring at the steering wheel or clockspring (airbag circuits).
- [ ] For long sessions with the ignition on, use a battery maintainer. If using Ready mode to
      charge the 12V battery instead, the engine may start by itself: outdoors only.

## 1. CarPlay on the bench ([plan §3](plan.md#3-raspberry-pi-and-software), [§10](plan.md#10-phone-management))
- [ ] Pi 5 (4 GB), Active Cooler, high-endurance microSD, USB mic; the small HDMI screen as the
      test screen.
- [ ] Build FastCarPlay from the fork's `main` branch; udev rule for the dongle; PipeWire.
- [ ] Update the dongle firmware once, record the version (message type 204), then freeze it.
- [ ] Confirm the dongle is found automatically and links cleanly (the two USB fixes).
- [ ] Decoder: startup log shows `threads 1 (slice/none)`; compare latency with
      `decode-slice-threads = false`.
- [ ] Wireless and wired CarPlay / Android Auto: video, audio, touch, mic, nav prompts over
      music.
- [ ] `on-connect-script` / `on-disconnect-script` and the key pipe.
- [ ] Protocol dump (`log-level = 6`, `decoder.py`) with two phones paired: paired-list format.
- [ ] Control socket with two phones: `list`, `inrange`, `connect` (does it need `disconnect`
      first?), `forget` (still gone after a power cycle?), `pair`.
- [ ] Find which dongle port takes a wired phone.
- [x] Find the dongle messages for connecting a specific phone and forgetting one (AutoKit).
- [x] Control socket written (merged into the fork's `main`).
- [ ] Pi 5 example `settings.txt` and a systemd service on the fork.
- [ ] Pi image (`pi/image/install.sh`): includes `qml6-module-qtquick3d-helpers` for the Car
      page (bloom, procedural meshes); Car page frame rate on the Pi 5 with bloom and beams.
- [ ] Glue service: autoconnect order. Phones page: priority, autoconnect per phone, switch,
      forget, pair.

## 2. MS-CAN logging ([plan §11](plan.md#11-can-logging))
- [ ] OBDLink EX on the OBD port, switched to MS-CAN, in monitor-all mode, logging to a file on
      a laptop. Convert the logs for SavvyCAN with a small script.
- [ ] If the EX drops frames on a busy bus, or for very long logs: XIAO ESP32S3 + SN65HVD230
      (terminator removed) as a GVRET sniffer on an OBD splitter, straight into SavvyCAN.
- [ ] Log ignition and key states, and every ID over long drives.
- [ ] With the factory radio in: find the active-source message; log every source's ID (AM, FM, CD, SiriusXM, AUX, SYNC/USB) and the Media cycle
      order; log every wheel button in FM,
      SYNC/USB and during a SYNC call.
- [ ] Does a short press of Media cycle sources?
- [ ] FORScan module list: is there an FDIM? Find the ACM's top-display frames (text, icons,
      rate) across sources and screens ([plan §12](plan.md#12-top-display)).

## 3. SYNC iPod test ([plan §7](plan.md#7-audio))
- [ ] Build ipod-gadget and its client on the Pi 5 (USB-C power/data splitter), or a Pi Zero 2 W.
- [ ] SYNC audio audible (factory radio in); connect to the SYNC USB cable.
- [ ] Test tone, music, then Seek and play/pause from the wheel. Save the iAP trace either way.
- [ ] What the top display shows with the real iPod classic on SYNC (track title?).
- [ ] If SYNC refuses it: try a fake one-track library; otherwise plan the AUX fallback.

## 4. Radio teardown ([plan §5](plan.md#5-video), [§6](plan.md#6-touch))

The radio is out of the car now, so the unpowered work happens on the bench. Every
measurement with the radio running happens **in the car**, never on the bench:
1. Battery disconnected, radio plugged into its harness, pulled forward out of the dash (dash
   trim off and protected with tape or a towel). Use harness extensions if the leads are short.
2. Covers off as needed; the board supported, nothing resting on the dash metal.
3. Reconnect the battery, ignition to run (battery maintainer on for long sessions).
4. Probe with the scope, logic analyzer or meter; clip grounds to the radio's ground only.
5. Ignition off and battery disconnected before moving or re-seating anything.

Unpowered (bench):
- [x] Radio part number: 9L8T-18K931-BC / NA6W-4202BF.
- [ ] Photograph the unit, rear connectors, every board and every ribbon cable. (Display board
      both sides and the panel done 2026-12-09; main board still to do.)
- [x] LCD panel part number: **LTA065B1D1F** (Toshiba Matsushita), 800x480 parallel RGB666,
      60 Hz, from its documented siblings (plan §5). No public datasheet: ask a distributor
      for the PDF.
- [ ] Panel pin map: continuity from CN804's pins to the TC90A96BFG (and to the supply parts),
      to find the RGB, clock, sync, DE and supply pins.
- [x] Path from the main board to the panel: through the display board (Xanavi NA6W-4200:
      CN806 from the main board, the TC90A96BFG, CN804 to the panel).
- [x] Touch type: 4-wire resistive, 4-trace flex (plan §5).
- [x] Connectors: CN804 the panel video, CN701 the 4-pin touch, CN101 the panel's 8-trace
      flex, CN001/CN002/CN003 the front buttons (plan §5).
- [ ] CN101's 8 pins: what each goes to (supplies, a sensor?).
- [ ] Free space near the disc drive.

Powered (in the car):
- [ ] Touch drive voltage.
- [ ] Factory touch controller's drive phases (logic analyzer, ideally a scope).
- [ ] Panel video signals and timing: DCLK frequency, HSYNC/VSYNC/DE polarity and porches on
      CN804 (scope or logic analyzer), to set the Pi's DPI timing to match.
- [ ] 3.3V/5V rails (for powering the mux and touch switch from the radio side); heat after a
      long run.
- [ ] GPS antenna bias voltage (plan §3).
- [ ] Photograph every SYNC screen, day and night: button style (font, colors, shape) and a dead spot for the extra button. Also every screen
      with a way into SYNC, and where its SYNC buttons are (the screen map for early switching).

## 5. Interposer harness ([plan §8](plan.md#8-steering-wheel-buttons-and-the-interposer-harness))
- [ ] Factory radio pigtail (female) + aftermarket Ford harness (male), joined pin-for-pin.
- [ ] Continuity-check every pin before plugging in.
- [ ] Pass-through test: radio, SYNC and buttons work exactly as stock.
- [ ] Radio unplugged: wheel-side SWC− to chassis; each button's resistance on both pairs.
      Which pair Seek− and Voice are on; if the same pair, the reading with both held.
- [ ] Passive readings from the breakouts (SWI 2 idles at ~5V to ground: divide down).
- [ ] Intercept board: wheel-side ADC inputs, optoMOS + resistor per button through an
      MCP23017, idle resistance, bypass relay to stock.
- [ ] Test pass-through mode, swallowing, and a synthetic Media press.
- [ ] Fail-safe: buttons work as stock with the I/O node unpowered, with the Pi off, and with the
      I/O node's firmware frozen (the alive line drops the relay).
- [ ] Voice: short press → SYNC voice recognition (on release); hold with a phone connected →
      Siri / Google Assistant from any screen; hold with no phone → CarPlay / Android Auto
      pairing page and `pair`. Check whether SYNC uses a held Voice press.
- [ ] Seek− + Voice held ~1 s opens the Pi's screens (and goes back to factory); neither press
      reaches the radio; Seek− alone still seeks.

## 6. Video ([plan §5](plan.md#5-video))
- [ ] Choose the converter to HDMI and the split for the panel interface.
- [ ] TC358743 capture on the Pi 5 (in the car, radio running): check it accepts the panel's timing.
- [ ] Pi output at the panel's exact native timing (DPI direct, or HDMI → converter).
- [ ] Mux powered from the radio side, default radio direct; switch during vertical blanking.
- [ ] SYNC screen detection (template match, day and night), per-frame gating of the button.
- [ ] Screen map of the ways into SYNC; switch on touch-down in a SYNC zone, wheel Voice/Phone
      or the source message; fall back after ~1 s if no SYNC screen comes.
- [ ] Start-up: wait for the Ford boot (and any warning screen) to finish, then auto-show the
      phone if the Carlinkit connected one; otherwise stay factory until the button.
- [ ] Design A on the real panel; switch to B if the mux switching flickers.

## 7. Touch ([plan §6](plan.md#6-touch))
- [ ] Develop on a spare 4-wire resistive panel first.
- [ ] Touch switch, default factory, powered from the radio side.
- [ ] I/O node as a USB HID resistive touchscreen in Pi mode.
- [ ] Passive reading in factory mode; taps on the SYNC-screen button open the Pi's screens.

## 8. Audio integration ([plan §7](plan.md#7-audio))
- [ ] FastCarPlay audio through PipeWire to `iPodUSB`; SYNC Seek and play/pause into the key
      pipe.
- [ ] Automatic switch to SYNC/USB on CarPlay start and on a call (synthetic Media press until
      the active-source message shows SYNC).
- [ ] FastCarPlay hook: dongle call / Siri / nav audio commands as control-socket events.
- [ ] Call on AM/FM, CD and SiriusXM: cut to SYNC/USB on ring, back to the same source on
      hang-up; a source change during the call is switched straight back to SYNC/USB.
- [ ] From the logs: a source-select message for the ACM. If found, gateway sends it; time the
      switch both ways. Only if near-instant: nav prompts on any source.
- [ ] Siri / Google Assistant from a held Voice press on any screen, with the automatic switch to
      SYNC/USB so the assistant is heard.
- [ ] AUX fallback only if SYNC rejects the emulated iPod.

## 8b. Top-display gateway ([plan §12](plan.md#12-top-display))
- [ ] From the logs: the ACM's top-display IDs, frame format, rate, anything the FDIM sends back.
- [ ] Battery off: measure MS-CAN termination on the car side and the radio side of C240B 15/16.
- [ ] ESP32-C6 + two SN65HVD230 (terminators off), forward-only firmware; bench test between two
      CAN adapters (or the XIAO and the I/O node) for delay and error isolation.
- [ ] DPDT relay, NC straight through; termination per half; into the interposer box.
- [ ] In the car: forward-only first (everything as stock), then replacement while the Pi's
      screens are up; check the display returns to stock on leaving and on a Pi crash.

## 9. Console USB router ([plan §9](plan.md#9-console-usb-router))
- [ ] Bench-test Mux C with the Kenwood: Stock, Pi hub and Carlinkit paths.
- [ ] Phone detection → Carlinkit; back to the Pi hub on unplug, with the timeout fallback.
- [ ] Mux S (SYNC ↔ console or Pi), separate VBUS switching, ESD protection.
- [ ] Music player page: stick music through the iPod stream; "Send to SYNC" and "Back to Pi"
      buttons; key-on starts in Pi mode.

## 10. Power and install ([plan §13](plan.md#13-power-and-install))
- [ ] Always-on low-quiescent regulator for the I/O node from C240A 1, fused.
- [ ] 12V→5V 5A buck converter with enable, fed from C240A 1 through the interposer with a ~5 A
      inline fuse; heavy ground under a radio mounting bolt; Pi on GPIO 5V,
      `usb_max_current_enable=1`, EEPROM `POWER_OFF_ON_HALT=1`.
- [ ] Ignition sense (C240A 15, optocoupler); start on power; shutdown after the key-off wait,
      halt signal (`gpio-poweroff`) then cut-off, ~60 s backup timeout, low-battery early
      shutdown.
- [ ] Heartbeat watchdog: every switch back to stock if the Pi stops.
- [ ] Powered USB hub, enclosure, cooling, mounting, strain relief. Check temperatures in
      summer before closing the dash.
