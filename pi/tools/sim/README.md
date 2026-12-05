# Desktop sim

Runs EscaPi on a Linux or macOS desktop against the fakes (no car, no Pi), with a controls page
for every command the fakes take.

Start the sim, then the controls (Python 3, standard library only; the page opens in the browser
and reflows to any window size):

```sh
pi/tools/sim/simrun.sh start
pi/tools/sim/simrun.sh panel        # http://127.0.0.1:8765
pi/tools/sim/simrun.sh stop
```

`simrun.sh` finds the shell at `pi/shell/build-mac/bin/shell`, `pi/shell/build/shell` or
`~/build-shell/shell` (or set `SHELL_BIN`); `CAR`, `LOGOS` and `MUSIC` are passed to it. Logs go to
`/tmp/simrun/logs`. Single commands work too: `simrun.sh cmd speed 30`, `simrun.sh ipcmd next`.

The panel writes to the FIFOs `/tmp/simrun/in` (car fakes) and `/tmp/simrun/ipin` (iPod fake);
other paths: `panel.py --car-fifo PATH --ipod-fifo PATH`.

Over Tailscale: `simrun.sh panel --host <this machine's Tailscale IP>` (`tailscale ip -4`), then open `http://<that IP>:8765` from any device on the tailnet. The panel has no login, so only bind it to a private network.
