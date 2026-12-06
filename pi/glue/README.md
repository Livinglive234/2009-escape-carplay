# glue

The Pi's glue service: the state machine that decides what the panel shows, where the audio
goes and what the USB router does. Design: [docs/pi-software.md](../../docs/pi-software.md).

Done so far:
- `glue/state.py`: the state machine (pure logic, no I/O).
- `glue/links/`: JSON-lines links to the I/O node and the gateway (USB serial or a Unix socket),
  and FastCarPlay (control socket and key pipe).
- `glue/sources.py`: gets the radio onto a source, by the gateway's direct select or Media
  presses until MS-CAN reports it.
- `glue/main.py`: wires it all together.
- `glue/fakes`: a fake I/O node (with a fake radio that steps sources on Media presses) and a
  fake FastCarPlay, so the whole service runs on a laptop.

Still to come: the shell link, compositor focus, the ipod client link and MS-CAN decoding.
Until the shell exists, FastCarPlay coming up counts as "Pi ready", and nothing reports the
Ford boot as done, so a phone never auto-shows yet.

Python 3.11+, no dependencies.

```bash
python3 -m unittest                        # run the tests
python3 -m glue.sim                        # type events into the state machine directly
python3 -m glue.fakes /tmp/glue-sim        # terminal 1: the fakes (type `help`)
python3 -m glue.main --sim /tmp/glue-sim   # terminal 2: glue against them
python3 -m glue.fakes.shell /tmp/glue-sim  # terminal 3: text stand-in for the shell
```

Car page commands in the fakes (terminal 1): `speed <mph>`, `pedal <0-100>`,
`gauge <name> <value>` (e.g. `gauge light_pct 20`), `light park|low|high|fog|brake|reverse|dome
on|off`, `turn left|right|hazard|off`, `door fl|fr|rl|rr|liftgate|glass|hood open|close`,
`tpms <fl> <fr> <rl> <rr>`, `dtc <code> [stored|pending|permanent] [mil]`, `dtc none`.
Wi-Fi and desktop: `wifi saved <ssid> [auto]`, `wifi range <ssid> <signal>|off`,
`wifi forget <ssid>` (glue reads them from `wifi.json`, standing in for NetworkManager), and
`desktop logout` (the sim's desktop session is `glue.fakes.desktop`).
Wireless radar (the fake radar node on `radar.sock`): `radar demo` (a crowd plus a few watched
devices), `radar add <axon|cradlepoint|flock|motorola|apple|...|random> <ap|client|ble> <rssi>`,
`radar clear`, the hunting antenna: `radar hunt on|off` (plug it in or out), `radar aim <degrees>`.
Parking aid: `park <ol> <il> <ir> <or>` (inches, `-` for nothing), `park off`.
Hybrid battery (the fake BECM): `hv current <A>|auto`, `hv weak <block> <mV>`, `hv weak off`,
`hv soc <pct>`.

To try it with the real shell instead of the text stand-in (`python3 -m glue.fakes.shell`), see
`pi/shell/README.md`.
