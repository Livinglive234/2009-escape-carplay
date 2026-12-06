#!/usr/bin/env python3
"""Sim controls for EscaPi: every command the fakes take, as buttons on a web page.

Python standard library only. Serves a page on http://127.0.0.1:8765 that reflows as the window is
resized. Each button sends one line to the fakes through their FIFOs (as simrun.sh sets them up):
the car fakes read /tmp/simrun/in, the iPod fake (SYNC's keys) reads /tmp/simrun/ipin.

    python3 pi/tools/sim/panel.py [--port 8765] [--car-fifo PATH] [--ipod-fifo PATH] [--no-browser]
"""
import argparse
import errno
import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EscaPi sim controls</title>
<style>
 :root { color-scheme: light dark; font: 14px system-ui, sans-serif; }
 body { margin: 0; padding: 10px 10px 40px; }
 main { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 8px; align-items: start; }
 fieldset { border: 1px solid #8884; border-radius: 8px; margin: 0; padding: 6px 8px 8px; display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
 legend { font-weight: 600; padding: 0 4px; }
 button, select, input { font: inherit; }
 button { padding: 5px 9px; border-radius: 6px; border: 1px solid #8886; background: #8881; cursor: pointer; }
 button.on { background: #2b6cb0; color: #fff; border-color: #2b6cb0; }
 label.slider { display: flex; align-items: center; gap: 6px; flex: 1 1 100%; }
 label.slider input { flex: 1; min-width: 80px; }
 label.slider output { min-width: 3.5em; text-align: right; font-variant-numeric: tabular-nums; }
 #status { position: fixed; left: 0; right: 0; bottom: 0; padding: 6px 12px; background: #8882; backdrop-filter: blur(6px); font-size: 13px; }
 #status.err { color: #c53030; }
</style></head><body><main id="m"></main><div id="status">ready</div>
<script>
const m = document.getElementById("m"), st = document.getElementById("status");
async function send(cmd, to = "car") {
  try {
    const r = await fetch("/send", { method: "POST", body: JSON.stringify({ cmd, to }) });
    const j = await r.json();
    st.textContent = j.ok ? cmd : "not sent (" + j.error + "): is the sim running?";
    st.className = j.ok ? "" : "err";
  } catch (e) { st.textContent = "panel server gone"; st.className = "err"; }
}
function box(title) { const f = document.createElement("fieldset"); f.innerHTML = "<legend>" + title + "</legend>"; m.append(f); return f; }
function btn(f, label, fn) { const b = document.createElement("button"); b.textContent = label; b.onclick = fn; f.append(b); return b; }
function toggle(f, label, fn) { const b = btn(f, label, () => { b.classList.toggle("on"); fn(b.classList.contains("on")); }); return b; }
function radio(f, items, fn, start) {     // items: [value, label]
  const bs = items.map(([v, l]) => { const b = btn(f, l, () => { bs.forEach(x => x.classList.remove("on")); b.classList.add("on"); fn(v); }); if (v === start) b.classList.add("on"); return b; });
}
function slider(f, label, lo, hi, start, fn, step = 1) {
  const l = document.createElement("label"); l.className = "slider";
  l.innerHTML = `<span>${label}</span><input type="range" min="${lo}" max="${hi}" step="${step}" value="${start}"><output>${start}</output>`;
  const i = l.querySelector("input"), o = l.querySelector("output");
  i.oninput = () => o.textContent = i.value; i.onchange = () => fn(Number(i.value));
  f.append(l); return i;
}
function select(f, opts, fn) { const s = document.createElement("select"); s.innerHTML = opts.map(o => `<option>${o}</option>`).join(""); s.onchange = () => fn(s.value); f.append(s); return s; }
function text(f, val, size) { const t = document.createElement("input"); t.value = val; t.size = size; f.append(t); return t; }
const onoff = v => v ? "on" : "off";

// ---- the car
let f = box("Ignition");
btn(f, "Ignition on", () => send("ign on")); btn(f, "Ignition off", () => send("ign off"));

f = box("Doors");
for (const [n, l] of [["fl","Driver"],["fr","Passenger"],["rl","Rear left"],["rr","Rear right"],["liftgate","Liftgate"],["glass","Liftgate glass"],["hood","Hood"]])
  toggle(f, l, on => send(`door ${n} ${on ? "open" : "close"}`));

f = box("Headlamps");
radio(f, [["off","Off"],["park","Parking"],["low","Low beam"],["high","High beam"]], md => {
  send(`light park ${onoff(["park","low","high"].includes(md))}`);
  send(`light low ${onoff(["low","high"].includes(md))}`);
  send(`light high ${onoff(md === "high")}`);
}, "off");
toggle(f, "Fog lights", on => send(`light fog ${onoff(on)}`));

f = box("Turn signals");
radio(f, [["left","◀ Left"],["off","Off"],["right","Right ▶"],["hazard","Hazards"]], v => send(`turn ${v}`), "off");

f = box("Driving");
const hold = btn(f, "Brake (hold)", () => {});
hold.onpointerdown = () => send("light brake on");
hold.onpointerup = hold.onpointercancel = () => send("light brake off");
toggle(f, "Brake on", on => send(`light brake ${onoff(on)}`));
toggle(f, "Reverse", on => send(`light reverse ${onoff(on)}`));
toggle(f, "Dome lights", on => send(`light dome ${onoff(on)}`));

f = box("Speed");
const sp = slider(f, "mph (backward with Reverse on)", 0, 80, 0, v => send(`speed ${v}`));
btn(f, "Stop", () => { sp.value = 0; sp.oninput(); send("speed 0"); });

f = box("Accelerator (brake + past 75% opens the launch screen)");
const pd = slider(f, "% down", 0, 100, 0, v => send(`pedal ${v}`));
btn(f, "Floor it", () => { pd.value = 100; pd.oninput(); send("pedal 100"); });
btn(f, "Lift off", () => { pd.value = 0; pd.oninput(); send("pedal 0"); });

f = box("Engine readings");
for (const [n, l, lo, hi, s, step] of [["rpm","RPM",0,6000,800,50],["load_pct","Load %",0,100,20,1],["assist_kw","Assist kW",-30,70,0,1],
                                       ["hybrid_soc_pct","Battery %",0,100,60,1],["volts","12 V",10,16,12.6,0.1],["light_pct","Daylight %",0,100,100,1]])
  slider(f, l, lo, hi, s, v => send(`gauge ${n} ${v}`), step);

f = box("Tire pressures (psi)");
const psi = {};
for (const [w, l] of [["fl","Front L"],["fr","Front R"],["rl","Rear L"],["rr","Rear R"]]) {
  f.append(l); psi[w] = text(f, "35", 3); psi[w].type = "number"; psi[w].style.width = "4em";
}
const tpms = () => send("tpms " + ["fl","fr","rl","rr"].map(w => psi[w].value).join(" "));
btn(f, "Send", tpms);
btn(f, "All 35", () => { for (const w in psi) psi[w].value = 35; tpms(); });

f = box("Trouble codes");
const code = text(f, "P0420", 7), kind = select(f, ["stored","pending","permanent"], () => {});
const mil = document.createElement("label"); mil.innerHTML = '<input type="checkbox"> Check engine light'; f.append(mil);
btn(f, "Add code", () => send(`dtc ${code.value.trim()} ${kind.value}` + (mil.querySelector("input").checked ? " mil" : "")));
btn(f, "No codes", () => send("dtc none"));

// ---- the rest
f = box("Power");
btn(f, "Ignition on", () => send("ign on")); btn(f, "Ignition off", () => send("ign off"));
btn(f, "RAP ends", () => send("rap end")); btn(f, "Key-off wait over", () => send("keyoff"));

f = box("Radio and wheel");
slider(f, "Radio knob (volume)", 0, 30, 10, v => send(`vol ${v}`));
select(f, ["fm","am","cd","siriusxm","sync-usb","aux"], v => send(`source ${v}`));
btn(f, "Seek+Voice combo", () => send("combo")); btn(f, "Voice (hold)", () => send("hold")); btn(f, "Voice (press)", () => send("voice"));
toggle(f, "Instant source select", on => send(`gw select ${onoff(on)}`));

f = box("Phones");
const wired = document.createElement("label"); wired.innerHTML = '<input type="checkbox"> Wired'; f.append(wired);
const w = () => wired.querySelector("input").checked ? " wired" : "";
btn(f, "iPhone (CarPlay)", () => send("phone iPhone" + w())); btn(f, "Pixel (Android Auto)", () => send("phone Pixel aa" + w()));
btn(f, "Phone leaves range", () => send("phone off")); btn(f, "Dongle unplugged", () => send("dongle off"));

f = box("Phone audio");
for (const k of ["call","nav","siri","media"]) toggle(f, k === "siri" ? "Siri" : k[0].toUpperCase() + k.slice(1), on => send(`${k} ${on ? "start" : "stop"}`));
const song = text(f, "Hey Jude / The Beatles", 22);
btn(f, "Phone's song", () => send("song " + song.value));

f = box("USB plugged in");
btn(f, "iPhone cable", () => send("usb apple")); btn(f, "Music stick", () => send("usb stick"));

f = box("SYNC keys (Pi music player)");
for (const [l, c] of [["Play","play"],["Pause","pause"],["Play/Pause","toggle"],["Prev","prev"],["Next","next"]]) btn(f, l, () => send(c, "ipod"));
toggle(f, "SYNC playing", on => send(`playing ${onoff(on)}`, "ipod"));

f = box("Wi-Fi (saved networks)");
const ssid = text(f, "Home", 10), sig = slider(f, "Signal", 0, 100, 70, () => {});
btn(f, "Save it", () => send(`wifi saved ${ssid.value}`));
btn(f, "Save (autoconnect on)", () => send(`wifi saved ${ssid.value} auto`));
btn(f, "In range", () => send(`wifi range ${ssid.value} ${sig.value}`));
btn(f, "Out of range", () => send(`wifi range ${ssid.value} off`));
btn(f, "Forget", () => send(`wifi forget ${ssid.value}`));

f = box("Wireless radar");
btn(f, "Demo crowd", () => send("radar demo"));
for (const k of ["axon", "cradlepoint", "flock"]) btn(f, "Add " + k, () => send(`radar add ${k} ${k === "axon" ? "ble" : "ap"} -60`));
btn(f, "Add private phone", () => send("radar add random client -65"));
toggle(f, "Hunting antenna plugged in", on => send(`radar hunt ${on ? "on" : "off"}`));
slider(f, "Aim °", 0, 359, 0, x => send(`radar aim ${x}`));
btn(f, "Clear", () => send("radar clear"));

f = box("Parking sensors (inches, 0 = nothing)");
const ps = [0, 0, 0, 0];
["Outer L", "Inner L", "Inner R", "Outer R"].forEach((l, i) => slider(f, l, 0, 80, 0, x => {
  ps[i] = x; send("park " + ps.map(d => d ? d : "-").join(" ")); }));
btn(f, "Clear", () => send("park off"));

f = box("Hybrid battery");
slider(f, "Current A", -80, 120, 0, x => send(`hv current ${x}`));
btn(f, "Current auto", () => send("hv current auto"));
slider(f, "SOC %", 20, 80, 55, x => send(`hv soc ${x}`));
const wb = text(f, "7", 3), wmv = text(f, "120", 4);
btn(f, "Weak block (mV low)", () => send(`hv weak ${Number(wb.value) - 1} ${wmv.value}`));
btn(f, "No weak block", () => send("hv weak off"));

f = box("Desktop session");
btn(f, "Log out", () => send("desktop logout"));
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1",
                    help="address to listen on, e.g. this machine's Tailscale IP (no login: only "
                         "use a private network)")
    ap.add_argument("--car-fifo", default="/tmp/simrun/in")
    ap.add_argument("--ipod-fifo", default="/tmp/simrun/ipin")
    ap.add_argument("--no-browser", action="store_true", help="don't open the page")
    a = ap.parse_args()
    fifos = {"car": a.car_fifo, "ipod": a.ipod_fifo}
    lock = threading.Lock()

    def write(to, cmd):
        path = fifos[to]
        if not os.path.exists(path):
            raise OSError(f"{path} missing")
        try:
            fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        except OSError as e:
            if e.errno == errno.ENXIO:
                raise OSError("nothing reads " + path) from None
            raise
        try:
            os.write(fd, (cmd + "\n").encode())
        finally:
            os.close(fd)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body, kind):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.reply(200, PAGE, "text/html; charset=utf-8")
            else:
                self.reply(404, "not found", "text/plain")

        def do_POST(self):
            if self.path != "/send":
                return self.reply(404, "not found", "text/plain")
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                cmd, to = str(req["cmd"]).replace("\n", " "), req.get("to", "car")
                with lock:
                    write(to, cmd)
                print(f"{to}: {cmd}", flush=True)
                self.reply(200, json.dumps({"ok": True}), "application/json")
            except (OSError, KeyError, ValueError) as e:
                self.reply(200, json.dumps({"ok": False, "error": str(e)}), "application/json")

    url = f"http://{a.host}:{a.port}/"
    try:
        srv = ThreadingHTTPServer((a.host, a.port), H)
    except OSError as e:
        if e.errno not in (48, 98):          # EADDRINUSE on macOS / Linux
            raise
        print(f"A panel is already running at {url}; opening it.", flush=True)
        if not a.no_browser:
            webbrowser.open(url)
        return
    print(f"EscaPi sim controls: {url}  (Ctrl+C to quit)", flush=True)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
