# I/O node firmware (ESP32-S3)

What it does is in [plan.md §4](../../docs/plan.md#4-io-node-esp32-s3); the link to glue is in
[pi-software.md §3](../../docs/pi-software.md#3-links-message-sets) and `main/link.h`.

```
main/
  logic/   pure C, no ESP-IDF: wheel buttons (hold-back, combo), switches + watchdog + power
           sequence (node.c), JSON-lines parsing. Unit-tested on any computer.
  hw/      ESP-IDF drivers: USB (CDC + HID touchscreen), ADC, MCP23017, CAN (TWAI), touch panel
  link.c   protocol with glue
  main.c   pins, the 2 ms control loop (also toggles the alive line), deep sleep
  config.h pins and car values: PLACEHOLDERS until the teardown and measurements
test/      host tests for logic/
```

**Host tests** (no ESP-IDF): `make -C test`

**Build** (ESP-IDF 5.3 or later): `idf.py set-target esp32s3 && idf.py build`, then
`idf.py -p /dev/ttyACM0 flash` the first time (hold BOOT if the TinyUSB port isn't up). Later
updates go over the same USB from the Pi.

**Safety, as built:**
- Every output starts at its stock level; the hardware pulls agree.
- The alive line is toggled only by the control loop (GPIO 3, every 2 ms: a 250 Hz square wave for the
  charge pump). If the loop stops, the line falls and every non-stock select drops.
- The task watchdog resets the chip if the control loop hangs for 2 s.
- No heartbeat from glue for 1 s, the USB port closed, or key-off: everything back to stock.
- No MCP23017: the bypass relay stays off, so the wheel stays wired straight to the radio.
- Wheel readings count only after 3 identical ones in a row (30 ms), so a reading caught between
  two buttons never reaches the radio. Synthetic presses from the Pi are 20 ms to 2 s.
- The Pi's power button is pressed at most once every 20 s (a press asks a running Pi to stop).
- USB router switching never blocks the control loop (the 50 ms VBUS break is timed, not waited).
- MS-CAN is listen-only: the node sends nothing, not even ACKs or error frames.

**To fill in before the car:** wheel ladder values and pairs, the optoMOS bit map, touch
calibration and drive voltage, the ignition input's polarity, the battery divider.
