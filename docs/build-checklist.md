# Build checklist

Staged plan. Details for each step are in [plan.md](plan.md); parts are in
[shopping-list.md](shopping-list.md).

## 0. Safety
- [ ] Disconnect the 12V battery and wait a few minutes before unplugging the radio.
- [ ] Bench-power the radio or cluster from a regulated 12V supply, never from the car.
- [ ] Nothing here touches the hybrid high-voltage system. Avoid transmitting on HS-CAN.
- [ ] For long sessions with the ignition on, use a battery maintainer. If using Ready mode to
      charge the 12V battery instead, the engine may start by itself: outdoors only.
- [ ] Never tap wiring at the steering wheel or clockspring (airbag circuits).

## 1. Bench: CarPlay on the Pi
- [ ] Pi 5 (4 GB), Active Cooler, high-endurance microSD, 7" HDMI test screen.
- [ ] Build and install FastCarPlay; set up the dongle's udev rule and `settings.txt`.
- [ ] USB mic for Siri and calls.
- [ ] Confirm wireless and wired CarPlay / Android Auto: video, audio, touch and mic.
- [ ] Test the `on-connect-script` / `on-disconnect-script` hooks and the key pipe.
- [ ] Run PipeWire; confirm navigation prompts play over music.
- [ ] Protocol dump (`log-level = 6`): document the paired-list message format.
- [x] Find the commands for "connect to this phone" and "forget this phone" (AutoKit: type 17,
      type-18 list rewrite; plan Part 11).
- [ ] Confirm type 17, the type-18 rewrite and command 1013 on the CPC200-CCPA.
- [x] FastCarPlay control socket (fork, `escape` branch).
- [ ] Test the control socket on the dongle; Phones page with priority order, autoconnect per phone,
      switch, forget and pair. Test with two phones.

## 2. MS-CAN logging (possible now, with the Kenwood installed)
- [ ] XIAO ESP32S3 + SN65HVD230 (termination resistor removed) as a sniffer, on an OBD
      splitter (MS-CAN on pins 3/11), feeding SavvyCAN.
- [ ] Log ignition and key states.
- [ ] After the factory radio is back: find the active-source message, and log every
      steering-wheel button in FM, SYNC/USB and during a SYNC call.
- [ ] Try a short press of Media/Voice: does it cycle sources?

## 3. SYNC iPod test
- [ ] Build ipod-gadget and its client on the Pi 5 (USB-C power/data splitter), or on a Pi Zero
      2 W as a known-good rig.
- [ ] Factory radio installed (or SYNC audio otherwise audible); connect to the SYNC USB cable.
- [ ] Test tone, then music, then Seek and play/pause from the wheel. Save the iAP trace.

## 4. Teardown of the factory radio
- [ ] Photograph the unit, rear connectors, every board and every ribbon cable.
- [x] Record the radio part number (9L8T-18K931-BC / NA6W-4202BF).
- [ ] Record the LCD panel part number; find its datasheet (resolution, interface, pinout).
- [ ] Identify the path main board -> panel (direct, or via a driver/timing board).
- [ ] Identify the touch lines and connector; measure the touch drive voltage.
- [ ] Capture the touch controller's drive phases (scope, or logic analyzer).
- [ ] Note free space, 3.3V/5V rails, and heat limits near the disc drive.
- [ ] Photograph every SYNC screen, day and night, to style the CarPlay icon and pick a dead
      spot for it.

## 5. Interposer harness
- [ ] Factory radio pigtail (female) + aftermarket Ford harness (male), joined pin-for-pin.
- [ ] Continuity-check every pin before plugging in.
- [ ] Pass-through test: radio, SYNC and buttons work exactly as stock.
- [ ] Use the breakouts: power, ignition sense, MS-CAN, passive button readings (SWI 2 idles at
      ~5V to ground; divide down for the ESP32).
- [ ] Measure wheel-side SWC− to chassis, and each button's resistance.
- [ ] Intercept board: optoMOS + resistor per button, idle resistance, relay bypass to stock.

## 6. Video path
- [ ] Choose the capture chain for the panel interface (to HDMI, then the TC358743 CSI bridge).
- [ ] Split the factory video so both the mux and the capture chain get a clean copy.
- [ ] Pi output at the panel's exact native timing (scaler, or DPI direct for parallel RGB).
- [ ] Mux powered from the radio side, default factory; switch during vertical blanking.
- [ ] SYNC screen detection (template match, day and night), per-frame gating of the icon.
- [ ] Decide between switching only on SYNC screens and keeping the Pi in the path.

## 7. Touch
- [ ] Touch switch (analog switch or relays), default factory.
- [ ] ESP32-S3 as a USB HID resistive touchscreen in Pi mode.
- [ ] Passive touch reading in factory mode, for the CarPlay icon's zone.

## 8. Audio integration
- [ ] FastCarPlay audio to the `iPodUSB` device; SYNC Seek/play-pause into its key pipe.
- [ ] Automatic switch to SYNC/USB (synthetic Media press, using the active-source message).
- [ ] AUX fallback only if SYNC rejects the emulated iPod.

## 9. Console USB router
- [ ] Bench-test Mux C with the Kenwood: stock, Pi hub and Carlinkit paths.
- [ ] Phone detection -> Carlinkit; switch back on disconnect (with a timeout fallback).
- [ ] Separate VBUS switching; ESD protection on the console side.

## 10. Power and install
- [ ] Always-on low-quiescent regulator for the ESP32-S3, from battery (C240A 1), fused.
- [ ] 12V -> 5V 5A buck converter with enable, on its own fused feed; Pi powered via GPIO 5V.
- [ ] Ignition sense via optocoupler (C240A 15); clean Pi shutdown on key-off.
- [ ] Heartbeat watchdog: all switches back to stock if the Pi stops.
- [ ] Powered USB hub, enclosure, active cooling, mounting and strain relief.

## 11. Cluster messages (separate project)
- [ ] Find which bus the cluster listens on (diagram set 14); prefer MS-CAN.
- [ ] Log all IDs over long drives; pick an unused, low-priority ID.
- [ ] Junkyard cluster on the bench; back up flash and EEPROM before any changes.
- [ ] Dedicated transmit node (XIAO ESP32S3): one ID, rate-limited, hardware TX cut-off.
- [ ] Cluster firmware: own warnings always override; text times out without refresh.
