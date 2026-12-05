# shell

Every screen of our own on the Pi, in Qt 6 / QML: home, phones, pairing, music, settings, and
the factory view with the SYNC-screen button. It talks to glue over a Unix socket. Design:
[docs/pi-software.md §4](../../docs/pi-software.md#4-shell-qt-6--qml).

**Not built yet:** written without Qt installed; the first build will likely need small fixes.

Still placeholders: the look (`qml/Theme.qml`, from the factory screen photos), the capture
view and SYNC detector, the music player, phone priority and autoconnect settings, and the
software's name on the SYNC-screen button.

## Build and run on a laptop

Needs Qt 6.4+ (Quick, Network) and CMake.

```bash
cmake -B build -S . && cmake --build build
```

On macOS: `brew install qt cmake`, then
`cmake -B build-mac -S . -DCMAKE_PREFIX_PATH=$(brew --prefix qt) && cmake --build build-mac`;
the binary is `build-mac/bin/shell` (in `bin/` because macOS's case-insensitive filesystem
would clash `shell` with the QML module's `Shell` folder). Much faster than WSL's software
rendering, but no guide to frame rates on the Pi.

With glue and the fakes running (see `pi/glue/README.md`):

```bash
./build/shell --socket /tmp/glue-sim/shell.sock --dev --size 800x480
```

`--dev` adds a bar under the panel area with buttons for what the car would report: Ford boot
done, a SYNC screen on or off, and a tap on the SYNC-screen button.
