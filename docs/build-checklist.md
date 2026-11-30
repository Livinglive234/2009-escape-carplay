# Build checklist

## 0. Safety
- [ ] Disconnect the 12V battery and wait a few minutes before unplugging the radio.
- [ ] Bench-power the radio from a regulated 12V supply, never from the car.
- [ ] Nothing here touches the hybrid high-voltage system or powertrain CAN.

## 1. Bench: CarPlay on the Pi
- [ ] Buy Carlinkit CPC200-CCPA (recheck react-carplay README for supported models first).
- [ ] Raspberry Pi 4 or 5, small HDMI display, SD card.
- [ ] Install react-carplay via its setup-pi script.
- [ ] Confirm wireless connection, video, audio and touch with the iPhone.

## 2. Teardown of the factory radio
- [ ] Photograph the unit, rear connectors, every board and every ribbon cable.
- [ ] Record the radio part number.
- [ ] Record the LCD panel part number; find its datasheet (resolution, interface, pinout).
- [ ] Identify the path main board -> panel (direct, or via a driver/timing board).
- [ ] Identify touch controller or raw touch lines; note the connector.
- [ ] Note free board space, 3.3V/5V rails, and heat limits near the disc drive.

## 3. Video path
- [ ] Pick a scaler that outputs the panel's native timing.
- [ ] Bench-prove the scaler driving the panel directly.
- [ ] Add the mux; switch during vertical blanking to avoid glitches.

## 4. Trigger
- [ ] Physical button first.
- [ ] Steering-wheel button via passive MS-CAN logging.
- [ ] Optional: touch-zone gesture.

## 5. Touch, audio, USB
- [ ] Split touch lines; feed the Pi as USB HID while in CarPlay mode.
- [ ] Put Pi audio into the radio's SYNC or aux source.
- [ ] Decide on the SYNC USB port (keep for media vs. redirect).

## 6. Power and install
- [ ] Fused switched 12V -> regulated 5V.
- [ ] Clean shutdown on key-off (protect the SD card).
- [ ] Mounting and strain relief behind the radio.
