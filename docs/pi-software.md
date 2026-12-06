# Pi software design

How the software on the Raspberry Pi 5 is put together. The hardware and the behavior it has
to produce are in [plan.md](plan.md); this file is the software side of it.

**Choices:** the UI is **Qt 6 / QML (C++)**; the glue service is **Python (asyncio)**; the
CarPlay client is **FastCarPlay** from our fork. Everything talks in **JSON lines** (one JSON
object per line) over Unix sockets or USB serial.

---

## 1. Processes

```
                         ┌──────────────── labwc (Wayland compositor, KMS) ───────────────┐
                         │  FastCarPlay window (fullscreen)   Shell window (fullscreen)   │
                         └───────────▲───────────────────────────────▲────────────────────┘
                                     │ control socket, key pipe      │ shell socket
 I/O node  ──USB serial──┐           │ events (call/nav/siri)        │
 gateway   ──USB serial──┴──►  glue (Python)  ◄──────────────────────┘
                               │      │   ▲
                               │      │   └── gpsd (GPS)
                 ipod client ◄─┘      └──► PipeWire (routing to iPodUSB)
                 (Go, iAP)                 
                     │
         ipod-gadget (kernel) ──USB-C──► SYNC
```

| Process | What it does | Started by |
|---|---|---|
| **labwc** | Wayland compositor straight on KMS (no desktop). Shows one fullscreen window at a time | systemd (user session, autologin) |
| **FastCarPlay** | Carlinkit link, CarPlay / Android Auto video, audio, touch, mic. Control socket for phones; emits audio-purpose events | systemd, after labwc |
| **Shell** (Qt/QML) | Every screen of our own: factory capture view with the SYNC-screen button, home, music player, phones, settings, pairing, top-display preview. Also SYNC-screen detection | systemd, after labwc |
| **glue** (Python) | The brain: state machine, talks to every other piece. No UI | systemd, first |
| **ipod client** (Go, oandrew/ipod, patched) | Answers SYNC's iAP, reports track metadata, forwards SYNC's play/pause/seek to glue | systemd, when `/dev/iap0` appears |
| **PipeWire + WirePlumber** | Audio routing: FastCarPlay and the music player to the `iPodUSB` sink; mic from the USB mic | systemd user session |
| **gpsd** | The USB GPS receiver (shared roof antenna) | systemd |

Separate processes so one crashing doesn't take the rest. systemd restarts each; if glue dies,
its heartbeat to the I/O node stops and the car goes back to stock on its own.

---

## 2. Glue: the state machine

Glue holds the whole system's state and decides everything. The other processes only report
events and carry out commands.

### State

| Part | Values |
|---|---|
| **Display** | `booting` (Pi not ready, radio direct) · `factory` (radio direct) · `factory-overlay` (Pi shows the captured factory picture, button drawn on SYNC screens) · `pi` (Pi's own screens or CarPlay, touch to the Pi) |
| **Pi page** (when `pi`) | `carplay` · `home` · `music` · `phones` · `settings` · `pairing` |
| **Phone** | `none` · `connecting` · `connected` (name, CarPlay or AA, wired or wireless) |
| **Audio** | active source (from MS-CAN) · `saved_source` (what to return to) · call / nav / Siri active |
| **USB router** | `pi` · `wired-phone` · `stock` |
| **Power** | `ignition-on` · `key-off-wait` · `shutting-down` |
| **Ford boot** | `not-done` · `done` (factory screen steady, any warning accepted) |

### Main rules

| Event | Action |
|---|---|
| Pi ready (shell rendered, FastCarPlay up) | Send `READY` to the I/O node, start heartbeat; display `factory` |
| Ford boot done and phone connected (start-up only) | Display `pi`, page `carplay`; audio cut-in to SYNC/USB |
| Shell: SYNC screen appearing on a mapped touch / wheel Voice-Phone / source → SYNC | Display `factory-overlay` (early switch) |
| Shell: no SYNC screen within ~1 s, or a non-SYNC screen | Display `factory` |
| Touch on the SYNC-screen button (I/O node, passive) | Display `pi`, last page (CarPlay if connected, else home) |
| Wheel combo Seek− + Voice | Toggle `pi` ↔ `factory` |
| "Factory" button in the shell | Display `factory` |
| Wheel Voice held, phone connected | Siri key to FastCarPlay; audio cut-in if not on SYNC/USB |
| Wheel Voice held, no phone | Page `pairing`, `pair` to the dongle |
| FastCarPlay `siri` start / stop | Same as a call: save, hold SYNC/USB, return |
| FastCarPlay `call-start` | Save source, cut in to SYNC/USB, hold it there; optional call screen; caller to top display |
| Source changes during a call or Siri | Switch straight back to SYNC/USB (during a nav prompt the driver's pick wins) |
| FastCarPlay `call-stop` | Return to `saved_source` |
| `nav-start` / `nav-stop` (only if direct source select works) | Cut in / return |
| Volume reading changes, on our screens | Volume popup (or the top display, as a fallback) |
| Call starts / ends | Radio stepped to the call volume / back to the music volume (Vol presses) |
| Popup: main bar / nav / Siri | Vol presses / FastCarPlay `gain aux` / `gain main` while Siri is active |
| Phone drops and reconnects | Return to what was shown before the drop |
| Console USB: phone plugged (Pi mode) | Router `wired-phone` |
| Music page "Send to SYNC" / "Back to Pi" | Router `stock` / `pi` |
| Ignition off | `key-off-wait` (a few minutes), then shutdown sequence (plan §13) |
| Ignition on during the wait | Back to `ignition-on`, nothing restarts |

Display changes go out as commands: mux and touch-switch selects to the I/O node, window focus
to labwc, page to the shell. Glue sends them in one place so they can't get out of step.

### Code layout

```
pi/glue/
  main.py            asyncio loop, wiring
  state.py           the state above + the rules (pure, unit-tested, no I/O)
  links/
    ionode.py        I/O node serial
    gateway.py       top-display gateway serial
    fastcarplay.py   control socket, key pipe, events
    shell.py         shell socket
    ipod.py          ipod client socket
    compositor.py    window focus (labwc foreign-toplevel, via wlrctl; app ids
                     `escapi-shell` and `fastcarplay`)
    gps.py           gpsd
  sources.py         source selector (direct select, else Media presses)
  volume.py          volume: popup, call volume, nav / Siri levels (pure, tested)
  phones.py          phone policy (priority, autoconnect, switching) and its store on /data
  sim.py, fakes/     fake I/O node, radio, FastCarPlay and shell for running on a laptop
```

`state.py` takes events and returns commands, with no I/O, so every rule above is a unit test.

---

## 3. Links (message sets)

All JSON lines. Each link has a `hello` with a protocol version on connect.

Messages to and from the ESP32s carry their type in `t` (`{"t":"mux","to":"pi"}`); FastCarPlay
uses its own `event` / `cmd` form.

**I/O node (USB serial, `/dev/io-node` via a udev rule):**
- Pi → node: `ready`, `hb` (every 250 ms), `mux` {`radio`|`pi`}, `touch` {`factory`|`pi`},
  `usb` {mode}, `wheel` {`press` button, ms} (synthetic presses), `phone` {connected:bool},
  `shutdown-ok`.
- Node → Pi: `ign` {on|off}, `wheel` {button, `down`|`up`|`combo`|`hold`}, `ftouch` {x, y,
  `down`|`up`} (passive factory touches), `can` {id, data} (filtered MS-CAN: source, lights,
  doors…), `source` {name} (until MS-CAN decoding exists), `usb-detect` {vid, pid}, `shutdown` (key-off wait over), `batt` {volts}.

**Gateway (USB serial, `/dev/can-gw`):**
- Pi → gateway: `top` {lines, icons, priority, timeout}, `top-release`, `source` {id} (direct
  select, if decoded).
- Gateway → Pi: `status` {forwarding, relay, errors}.

**Cluster node:** later, see [future.md](future.md#cluster-messages).

**FastCarPlay:** the existing control socket (`docs/control-socket.md` in the fork), plus new
`audio` events (in the fork's `main`): `{"event":"audio","kind":"call","start":true,"code":4}`,
kinds `call`, `nav`, `siri`, `media`, `alert`, from the dongle's audio commands (codes 4–13,
still to confirm on this dongle). Keys go through
the key pipe.

**Shell (Unix socket `/run/user/…/shell.sock`, glue is the server):**
- Glue → shell: `music-key` {key}, `music-pause`, `page` {name}, `overlay` {on|off}, `phones` {dongle, connected, connecting,
  phones: [{address, name, autoconnect, inrange, connected}] in priority order}, `status` {phone, source,
  call…}.
- Shell → glue: `sync-screen` {screen id, `on`|`off`}, `button` {name}, `phone` {action: connect|disconnect|forget|autoconnect|move|pair|inrange|search}, `music` {title, artist, album, duration_ms, position_ms, playing}, `ford-boot-done`,
  `dtc` {action: read|clear|ignore|unignore, code}. `wifi` {action: scan|connect|disconnect|forget, uuid};
  `desktop` {action: status|set|unlock|change, code, new}. `hv` {action: watch, on} (the battery page is open). `radar` {action: watch, on} (the radar page is open). Buttons `desktop`,
  `leave-desktop-lock`. Car page buttons (`button` names):
  `rear-camera` (plate tap), `leave-reverse`, `leave-performance`, `dismiss-door-warning`.
- Glue → shell, car: `car` snapshot {doors, tpms, `speed_mph`, `lights` {park, low, high, fog,
  brake, reverse, turn_l, turn_r, dome}, `gauges` {coolant_f, intake_f, ambient_f, volts,
  pedal_pct, assist_kw, light_pct, …}, `dtcs`, `mil`, `dtc_ignored`}; `dtc-result` {action:
  clear, code, ok, refused} (refused: the module said no, use Clear all) or {action: read, ok,
  count}. Settings include `reverse_any_screen`. `wifi` {networks [{name, uuid, ssid, signal, secure,
  active}] (saved and in range), scanning, busy, error, ip}; `desktop` {passcode_set,
  locked_for, error, ok}. `hv` {configured, source, missing, values, car_on, history}. `radar` {node, alerts, min_rssi, watched, count, devices} each second while its page is open; `radar-alert` {label, kind, mac, vendor, name, rssi} (a banner window over any screen). Pages `radar`, `hv-battery`, `wifi`, `desktop-lock`, `desktop` (the desktop session has the
  screen; glue focuses its window). Units are US (mph, °F, psi); `obd.py`
  converts the PCM's metric values as they are read.

**ipod client (Unix socket `/run/glue/ipod.sock`, glue is the server):** glue → client `track`
{title, artist, album, duration_ms, position_ms, playing}: what SYNC and the top display show,
from FastCarPlay's `media` events (the phone's now-playing info) and `audio` media start/stop.
With no phone the track is "EscaPi", since SYNC may refuse an iPod with nothing on it. Client →
glue `key` {play|pause|toggle|next|prev} (into FastCarPlay's key pipe), `sync` {playing}.
Stand-in: `python3 -m glue.fakes.ipod DIR`.

---

## 4. Shell (Qt 6 / QML)

One fullscreen app with all our screens, styled from photos of the Ford screens (fonts,
colors, button shapes). Native resolution of the panel, no scaling.

- **Factory view:** shows the captured factory video (TC358743 → V4L2) full screen, with the
  SYNC-screen button drawn on top only on frames the detector has passed.
- **SYNC detector** (C++, in the shell, on every captured frame): template match of small
  regions against references for each SYNC screen (day/night), and the screen map of the ways
  into SYNC with their touch zones. Reports `sync-screen` to glue; draws the button itself so
  the gating is per frame without a round trip.
- **Pages:** home (tiles: Apple CarPlay / Android Auto, Music, Car, Gauges, Desktop; Factory
  and a Settings cog at the top right), music player (stick library, "Send to SYNC" / "Back to Pi"), settings (with buttons
  for Phones, Wi-Fi and the desktop passcode), phones (Settings → Phones: priority,
  autoconnect, switch, forget, pair), pairing, wifi, "Factory" button on each.
- **Logos:** the Home button shows the connected phone's Apple CarPlay or Android Auto logo
  (both, dimmed, with no phone), and each phone on the Phones page shows the one it last used.
  The files are trademarks, so they are not in the repo: put `carplay.svg`/`.png` and
  `android-auto.svg`/`.png` in `/data/escapi/logos/` (`--logos DIR` to change). Without them
  the shell shows the names as text.
- **Music player** (C++ `MusicPlayer`, Qt Multimedia): plays the stick mounted at
  `/media/escapi-usb` (udev rule in `pi/system/udev/`, read-only) into PipeWire's default sink,
  the emulated iPod. It reports now playing to glue (`music`); glue shows that track on SYNC
  while the Pi's player is the active one, sends SYNC's play controls to it (`music-key`), and
  pauses it when the phone starts playing (`music-pause`). Starting it pauses the phone and puts
  the radio on SYNC/USB.
- **Car pages** (plan §14): `car` (3D model, doors, tires, lights, rolling road), `reverse`
  (rear camera), `performance` (launch screen), `codes` (trouble codes), `gauges`,
  `door-warning` (full screen over any page except `car`, which instead turns dark red with a
  pulsing ⚠ that dismisses on tap). Need `qml6-module-qtquick3d-helpers` (bloom, procedural meshes).
- **Input:** touch comes in as a normal touchscreen (the I/O node's USB HID) when in `pi`.

Code: `pi/shell/` (CMake, Qt 6 Quick, Multimedia for V4L2). Runs on a laptop with a recorded
capture file instead of the TC358743, for working on the UI and the detector without the car.

---

## 5. Audio routing (PipeWire)

- Default sink: `iPodUSB` (the ipod-gadget ALSA card), 44.1 kHz stereo.
- FastCarPlay's media and navigation streams mixed into it (nav prompts over music need
  PipeWire, not plain ALSA). Call audio goes the same way.
- The music player plays into the same sink, paused while CarPlay media plays.
- Source: the USB mic, for FastCarPlay's mic.
- WirePlumber rules pin these by device name so they survive replugging.

---

## 6. OS and boot

- **Raspberry Pi OS Lite (64-bit)**, no desktop. Autologin to a user that starts labwc.
- **Read-only root** (overlayfs) so a hard power cut can't corrupt it; a small writable
  **/data** partition for phones, settings and logs (ext4, `sync` after writes that matter).
- **Boot fast:** NVMe, trim unneeded services, start glue first and the shell and FastCarPlay
  in parallel. Measure the time from power to `READY` against the Ford boot.
- **config.txt / EEPROM:** `usb_max_current_enable=1`, `dtoverlay=gpio-poweroff` (halt
  signal), `POWER_OFF_ON_HALT=1`, `dtoverlay=dwc2,dr_mode=peripheral` on USB-C (ipod-gadget),
  the TC358743 overlay, the panel's output mode (DPI or HDMI timing).
- **udev:** stable names `/dev/io-node`, `/dev/can-gw`, by USB serial
  number; the Carlinkit rule for FastCarPlay.
- **Updates:** from a USB stick in Pi mode (signed bundle) or over SSH on the bench; also
  flashes the ESP32s with esptool.
- **Logs:** journald to /data, size-capped; glue logs every state change.

---

## 7. Repo layout

```
pi/
  glue/          Python package (above)
  shell/         Qt 6 / QML app
  system/        systemd units, labwc config, udev rules, tmpfiles, WirePlumber rules,
                 config.txt fragment, autologin, glue.json
  image/         install.sh, build-components.sh, setup-data.sh, packages, pi-gen stage
                 (see pi/image/README.md)
firmware/        io-node/ (ESP-IDF, logic host-tested); later gateway/
```

FastCarPlay stays in its own fork; the ipod client gets a small fork for the glue socket.

---

## 8. Build order

1. **glue `state.py` + tests**, with the fakes (done): the rules above run on a laptop.
2. **FastCarPlay hook** for `audio` events (done); glue's FastCarPlay link (done); phones policy (done).
3. **Shell skeleton**: home, phones and pairing pages on a desktop window (written, not yet built).
4. **On the Pi with the HDMI test screen:** labwc, FastCarPlay + shell, window switching,
   systemd units.
5. **iPod path** (after the SYNC iPod test): ipod client fork, PipeWire routing, music page.
6. **I/O node link** once its firmware exists; then the capture view and SYNC detector once
   the capture chain exists.
7. **Read-only root, boot time, power-off sequence.**

## Open points

- Window switching through labwc's foreign-toplevel protocol: check it's instant and
  flicker-free; fallback is the shell hiding itself over FastCarPlay.
- Whether Qt Multimedia's V4L2 path is fast enough for the capture view, or the shell needs its
  own V4L2 + dmabuf import.
- Name: **EscaPi** for now (the SYNC-screen button and the shell).
