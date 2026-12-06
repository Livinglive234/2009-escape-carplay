# Radar node

An ESP32-S3 that listens to the Wi-Fi and Bluetooth LE signals around the car and reports each
device to the Pi (plan §3, wireless radar). **Receive only:** Wi-Fi in promiscuous mode hopping
channels 1-13 (never associated, nothing transmitted), BLE passive scanning (no scan requests).

USB to the Pi (the S3's built-in USB Serial/JTAG, `/dev/radar-node` via a udev rule): one JSON
line per device every half second, merged on the node (strongest signal, any name seen):

```
{"t":"seen","kind":"ap|client|ble","mac":"aa:bb:cc:dd:ee:ff","rssi":-61,"ch":6,"name":"…","mfg":-1,"n":3}
```

`ap`: an access point (beacons, probe responses), `name` its SSID. `client`: a device probing
for networks, `name` the SSID it asks for ("" for any). `ble`: an advertisement, `name` the
advertised name, `mfg` the manufacturer company id. The Pi (glue `radar.py`) names makers from
the MAC's OUI and checks its watch list.

**Two roles, one firmware:** the main node (an omni antenna, always on) and the hunting node (a
directional antenna, plugged in to find something): **GPIO 4 tied to ground** at start-up makes
it the hunting node. The hello line says which (`"role":"main|hunt"`, repeated every 10 s).
The Pi can send `{"t":"lock","ch":6}` (stay on channel 6, to follow one device fast) and
`{"t":"hop"}`.

Build and flash (ESP-IDF 5.x): `idf.py set-target esp32s3 && idf.py build flash`.
Host tests for the frame parsing and merging: `make -C test`.

Board: any ESP32-S3 with an external antenna connector (U.FL / IPEX) and a 2.4 GHz antenna
mounted where it can see out of the car; the PCB-antenna boards work, with less range.
