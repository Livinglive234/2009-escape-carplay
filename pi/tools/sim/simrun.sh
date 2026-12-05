#!/usr/bin/env bash
# Run EscaPi on a desktop (Linux or macOS) against the fakes: the car fakes, the iPod fake, glue in
# sim mode and the shell. The fakes read commands from FIFOs, which panel.py (or `cmd`) writes to.
#
#   pi/tools/sim/simrun.sh start          start everything (logs in $OUT)
#   pi/tools/sim/simrun.sh cmd TEXT       one command to the car fakes (e.g. "speed 30")
#   pi/tools/sim/simrun.sh ipcmd TEXT     one command to the iPod fake (e.g. "next")
#   pi/tools/sim/simrun.sh panel          the controls page (panel.py)
#   pi/tools/sim/simrun.sh stop           stop everything
#
# Environment: SHELL_BIN (the shell binary; default build-mac/bin/shell, then build/shell, then
# ~/build-shell/shell), LOGOS, MUSIC, CAR (passed to the shell), OUT (logs; default /tmp/simrun/logs).
set -u
REPO=$(cd "$(dirname "$0")/../../.." && pwd)
SIM=/tmp/glue-sim; ST=/tmp/simrun; OUT=${OUT:-$ST/logs}

find_shell() {
    for s in "${SHELL_BIN:-}" "$REPO/pi/shell/build-mac/bin/shell" "$REPO/pi/shell/build/shell" "$HOME/build-shell/shell"; do
        [ -n "$s" ] && [ -x "$s" ] && { echo "$s"; return; }
    done
    echo "no shell binary found: build pi/shell or set SHELL_BIN" >&2; return 1
}

# write a line to a FIFO without hanging when nothing reads it
put() { [ -p "$1" ] || { echo "sim not running ($1 missing)" >&2; return 1; }
        ( echo "$2" > "$1" ) & w=$!; ( sleep 1; kill $w 2>/dev/null ) & wait $w 2>/dev/null; }

stop() {
    [ -p $ST/in ] && put $ST/in quit 2>/dev/null
    pkill -f "glue.main --sim" ; pkill -f "glue.fakes" ; pkill -f "tail -f $ST/" ; pkill -x shell
    return 0
}

case "${1:-}" in
start)
    SH=$(find_shell) || exit 1
    stop 2>/dev/null; sleep 0.5
    rm -rf $SIM $ST; mkdir -p $SIM $ST "$OUT"; mkfifo $ST/in $ST/ipin
    cd "$REPO/pi/glue" || exit 1
    (tail -f $ST/in | python3 -u -m glue.fakes $SIM > "$OUT/fakes.log" 2>&1) &
    sleep 1
    (tail -f $ST/ipin | python3 -u -m glue.fakes.ipod $SIM > "$OUT/ipod.log" 2>&1) &
    nohup python3 -m glue.main --sim $SIM -v > "$OUT/glue.log" 2>&1 < /dev/null &
    sleep 2
    nohup "$SH" --dev --socket $SIM/shell.sock ${LOGOS:+--logos "$LOGOS"} ${MUSIC:+--music "$MUSIC"} \
        ${CAR:+--car "$CAR"} > "$OUT/shell.log" 2>&1 < /dev/null &
    echo "started: $SH (logs in $OUT)";;
cmd)   shift; put $ST/in "$*" && echo "fakes: $*";;
ipcmd) shift; put $ST/ipin "$*" && echo "ipod: $*";;
panel) shift; exec python3 "$REPO/pi/tools/sim/panel.py" "$@";;
stop)  stop; echo stopped;;
*)     sed -n '2,12p' "$0"; exit 1;;
esac
