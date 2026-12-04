#!/usr/bin/env python3
"""Make an outline editor for the Car page model's moving parts: one HTML file for a browser.

    python -I outline_editor.py "Ford Escape Hybrid 2008.3ds" editor.html [outlines.json]
                                [--paint "#rrggbb"]

Three views of the painted model: Side (doors, plus where the liftgate and hood wrap round the
sides), Back (liftgate), Top (hood, and the tops of the liftgate and doors). Drag
the points onto the real seams, double-click a line to add a point, right-click a point to
remove it, then "Save outlines" downloads outlines.json with all four outlines. Cut with it:

    python -I convert3ds.py "Ford Escape Hybrid 2008.3ds" escape.carparts outlines.json

The HTML has pictures of the model in it: like the model, keep it off the repo.
Plain Python 3, no packages (Windows, macOS, Linux).
"""

from __future__ import annotations

import base64
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # works with python -I too
import convert3ds as cv  # noqa: E402

W, H = 1500, 680

# Each view: which model axes go across (u) and up (v), with signs, and which way is towards the
# viewer. Outline points are stored as (a, b) model coordinates: a = sign_u * u, b = sign_v * v.
VIEWS = {
    # side, from the car's left: front on the left of the screen
    "side": {"u": (1, 1), "v": (2, 1), "depth": (0, 1),
             "parts": ["front", "rear", "liftgate_side", "hood_side"],
             "title": "Side: doors, liftgate & hood sides"},
    # back, from behind: the car's left (+x) on the left of the screen
    "back": {"u": (0, -1), "v": (2, 1), "depth": (1, 1), "parts": ["liftgate"],
             "title": "Back: liftgate"},
    # top, from above: front at the top, the car's left (+x) on the left
    "top": {"u": (0, -1), "v": (1, -1), "depth": (2, 1), "parts": ["hood", "liftgate_top", "door_fl_top", "door_fr_top",
                                                    "door_rl_top", "door_rr_top"],
            "title": "Top: hood, liftgate & door tops"},
}


def png(width, height, rgb):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    raw = b"".join(b"\0" + bytes(rgb[y * width * 3:(y + 1) * width * 3]) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def render(verts, faces, face_mat, view):
    (ua, us), (va, vs), (da, ds) = view["u"], view["v"], view["depth"]
    uvd = [(v[ua] * us, v[va] * vs, v[da] * ds) for v in verts]
    U0 = min(p[0] for p in uvd) - 0.3
    U1 = max(p[0] for p in uvd) + 0.3
    V0 = min(p[1] for p in uvd) - 0.3
    V1 = max(p[1] for p in uvd) + 0.3
    s = min(W / (U1 - U0), H / (V1 - V0))
    img = bytearray(bytes((30, 31, 36)) * W * H)
    zb = [-1e18] * (W * H)
    for fi, (a, b, c) in enumerate(faces):
        mat = face_mat[fi]
        if mat in ("Interieur", "Siege"):
            continue
        n = cv.norm(cv.cross(cv.sub(verts[b], verts[a]), cv.sub(verts[c], verts[a])))
        # Painted like the Car page (convert3ds.PALETTE, --paint), shaded so creases show.
        facing = abs(n[da])
        shade = max(0.3, min(1.15, 0.4 + 0.75 * facing ** 1.3 + 0.15 * n[2]))
        rgb = (cv.rgba(cv.PALETTE.get(mat) or cv.PAINT) if mat in cv.PALETTE else (0.6, 0.6, 0.6, 1))[:3]
        col = bytes(min(255, int(255 * ch * shade)) for ch in rgb)
        P = [((uvd[i][0] - U0) * s, (V1 - uvd[i][1]) * s, uvd[i][2]) for i in (a, b, c)]
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = P
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:
            continue
        for yy in range(max(0, int(min(y0, y1, y2))), min(H - 1, int(max(y0, y1, y2)) + 1) + 1):
            for xx in range(max(0, int(min(x0, x1, x2))), min(W - 1, int(max(x0, x1, x2)) + 1) + 1):
                w0 = ((x1 - xx) * (y2 - yy) - (x2 - xx) * (y1 - yy)) / area
                w1 = ((x2 - xx) * (y0 - yy) - (x0 - xx) * (y2 - yy)) / area
                w2 = 1 - w0 - w1
                if w0 < 0 or w1 < 0 or w2 < 0:
                    continue
                z = w0 * z0 + w1 * z1 + w2 * z2
                i = yy * W + xx
                if z > zb[i]:
                    zb[i] = z
                    img[3 * i:3 * i + 3] = col
    return {"img": base64.b64encode(png(W, H, img)).decode(), "S": s, "U0": U0, "V1": V1,
            "su": us, "sv": vs, "title": view["title"], "parts": view["parts"]}


PAGE = r"""<!doctype html><meta charset="utf-8"><title>Car part outlines</title>
<style>
 body{margin:0;background:#141418;color:#ddd;font:14px system-ui,sans-serif}
 #bar{padding:8px 12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
 button{background:#2c3550;color:#fff;border:1px solid #556;padding:6px 12px;border-radius:4px;cursor:pointer}
 button.on{background:#4a6fd0}
 #wrap{position:relative;width:__W__px;height:__H__px}
 svg{position:absolute;left:0;top:0;touch-action:none;user-select:none}
 img{user-select:none;-webkit-user-drag:none}
 .pt{cursor:grab} .lbl{font:12px monospace;fill:#fff;paint-order:stroke;stroke:#000;stroke-width:3px}
</style>
<div id="bar">
 <span id="tabs"></span>
 <span>drag points · double-click a line to add one · right-click a point to remove it</span>
 <label><input type="checkbox" id="fill" checked> fill</label>
 <button id="reset">Reset</button> <button id="save">Save outlines</button>
 <span id="pos"></span>
</div>
<div id="wrap"><img id="img" width="__W__" height="__H__">
<svg id="svg" width="__W__" height="__H__"></svg></div>
<script>
const VIEWS=__VIEWS__, start=__OUTLINES__;
let outlines=JSON.parse(JSON.stringify(start)), view="side", drag=null;
const colors={front:"#ff3fb4",rear:"#ffb020",liftgate:"#3fe0ff",hood:"#a0ff3f",
 liftgate_side:"#3fe0ff",hood_side:"#a0ff3f",liftgate_top:"#3fe0ff",
 door_fl_top:"#ff3fb4",door_fr_top:"#ff3fb4",door_rl_top:"#ffb020",door_rr_top:"#ffb020"};
const svg=document.getElementById("svg"), NS="http://www.w3.org/2000/svg";
const V=()=>VIEWS[view];
const toPx=([a,b])=>{const v=V();return[(a*v.su-v.U0)*v.S,(v.V1-b*v.sv)*v.S]};
const toModel=(x,y)=>{const v=V();return[+((x/v.S+v.U0)/v.su).toFixed(3),+((v.V1-y/v.S)/v.sv).toFixed(3)]};
function el(t,a){const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e}
function tabs(){const t=document.getElementById("tabs");t.innerHTML="";
 for(const k in VIEWS){const b=document.createElement("button");b.textContent=VIEWS[k].title;
  if(k===view)b.className="on";b.onclick=()=>{view=k;show()};t.append(b)}}
function show(){document.getElementById("img").src="data:image/png;base64,"+V().img;tabs();draw()}
function draw(){
 svg.innerHTML="";
 for(const name of V().parts){
  const pts=outlines[name], px=pts.map(toPx), c=colors[name];
  svg.append(el("polygon",{points:px.map(p=>p.join(",")).join(" "),fill:document.getElementById("fill").checked?c+"30":"none",stroke:c,"stroke-width":3}));
  px.forEach((p,i)=>{const q=px[(i+1)%px.length];
   const ln=el("line",{x1:p[0],y1:p[1],x2:q[0],y2:q[1],stroke:"transparent","stroke-width":12});
   ln.ondblclick=e=>{const r=svg.getBoundingClientRect();pts.splice(i+1,0,toModel(e.clientX-r.left,e.clientY-r.top));draw()};
   svg.append(ln)});
  px.forEach((p,i)=>{
   const dot=el("circle",{cx:p[0],cy:p[1],r:8,fill:c,stroke:"#000","stroke-width":2,class:"pt"});
   dot.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();drag={name,i};svg.setPointerCapture(e.pointerId)};
   dot.oncontextmenu=e=>{e.preventDefault();if(pts.length>3){pts.splice(i,1);draw()}};
   svg.append(dot);
   const t=el("text",{x:p[0]+9,y:p[1]-9,class:"lbl"});t.textContent=pts[i][0].toFixed(2)+", "+pts[i][1].toFixed(2);svg.append(t)});
 }
}
// The drag lives on the svg, which is never redrawn, so redrawing the points can't end it.
let pending=null;function redraw(){if(!pending)pending=requestAnimationFrame(()=>{pending=null;draw()})}
svg.onpointermove=e=>{const r=svg.getBoundingClientRect(),m=toModel(e.clientX-r.left,e.clientY-r.top);
 document.getElementById("pos").textContent=m[0].toFixed(2)+", "+m[1].toFixed(2);
 if(drag){outlines[drag.name][drag.i]=m;redraw()}};
svg.onpointerup=svg.onpointercancel=e=>{if(drag){drag=null;svg.releasePointerCapture(e.pointerId);draw()}};
document.getElementById("fill").onchange=draw;
document.getElementById("reset").onclick=()=>{for(const n of V().parts)outlines[n]=JSON.parse(JSON.stringify(start[n]));draw()};
document.getElementById("save").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(outlines,null,1)],{type:"application/json"}));a.download="outlines.json";a.click()};
show();
</script>
"""


def main(src, dst, outlines=None):
    if outlines:
        cv.load_outlines(outlines)
    verts, faces, face_mat, _ = cv.load_3ds(src)
    views = {name: render(verts, faces, face_mat, v) for name, v in VIEWS.items()}
    current = {"front": cv.FRONT_DOOR, "rear": cv.REAR_DOOR, "liftgate": cv.LIFTGATE,
               "hood": cv.HOOD, "liftgate_side": cv.LIFTGATE_SIDE, "hood_side": cv.HOOD_SIDE,
               "liftgate_top": cv.LIFTGATE_TOP,
               **{door + "_top": poly for door, poly in cv.DOOR_TOPS.items()}}
    page = (PAGE.replace("__W__", str(W)).replace("__H__", str(H))
            .replace("__VIEWS__", json.dumps(views))
            .replace("__OUTLINES__", json.dumps({k: [list(p) for p in v] for k, v in current.items()})))
    with open(dst, "w", encoding="utf-8") as f:
        f.write(page)
    print("open", dst, "in a browser")


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--paint" in args:
        i = args.index("--paint")
        cv.PAINT = args[i + 1]
        del args[i:i + 2]
    if len(args) not in (2, 3):
        sys.exit(__doc__)
    main(args[0], args[1], args[2] if len(args) == 3 else None)
