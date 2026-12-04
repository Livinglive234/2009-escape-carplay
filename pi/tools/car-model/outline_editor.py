#!/usr/bin/env python3
"""Make a door-outline editor for the Car page model: one HTML file you open in a browser.

    python -I outline_editor.py "Ford Escape Hybrid 2008.3ds" editor.html [outlines.json]

It shows the left side of the model with the front and rear door outlines over it. Drag the
points onto the real seams, double-click a line to add a point, right-click a point to remove
it, then "Save outlines" downloads outlines.json. Cut the model with it:

    python -I convert3ds.py "Ford Escape Hybrid 2008.3ds" escape.carparts outlines.json

The HTML has a picture of the model in it: like the model, keep it off the repo.
Works on Windows, macOS and Linux with plain Python 3 (no packages).
"""

from __future__ import annotations

import base64
import json
import struct
import sys
import zlib

import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # works with python -I too
import convert3ds as cv  # noqa: E402

W, H = 1600, 700
Y0, Y1, Z0, Z1 = -6.9, 6.9, -3.2, 3.0


def png(width, height, rgb):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    raw = b"".join(b"\0" + bytes(rgb[y * width * 3:(y + 1) * width * 3]) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def render(verts, faces, face_mat):
    """Left side (+x towards the viewer), front of the car on the left, shaded so panel shapes
    show. Interior left out."""
    s = min(W / (Y1 - Y0), H / (Z1 - Z0))
    img = bytearray(bytes((30, 31, 36)) * W * H)
    zb = [-1e18] * (W * H)
    for fi, (a, b, c) in enumerate(faces):
        mat = face_mat[fi]
        if mat in ("Interieur", "Siege"):
            continue
        n = cv.norm(cv.cross(cv.sub(verts[b], verts[a]), cv.sub(verts[c], verts[a])))
        # Painted like the Car page (convert3ds.PALETTE, --paint), shaded so creases show.
        shade = max(0.3, min(1.15, 0.4 + 0.75 * abs(n[0]) ** 1.3 + 0.2 * n[2]))
        rgb = (cv.rgba(cv.PALETTE.get(mat) or cv.PAINT) if mat in cv.PALETTE else (0.6, 0.6, 0.6, 1))[:3]
        col = bytes(min(255, int(255 * ch * shade)) for ch in rgb)
        P = [((verts[i][1] - Y0) * s, (Z1 - verts[i][2]) * s, verts[i][0]) for i in (a, b, c)]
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
    return png(W, H, img), s


PAGE = r"""<!doctype html><meta charset="utf-8"><title>Door outlines</title>
<style>
 body{margin:0;background:#141418;color:#ddd;font:14px system-ui,sans-serif}
 #bar{padding:8px 12px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
 button{background:#2c3550;color:#fff;border:1px solid #556;padding:6px 12px;border-radius:4px;cursor:pointer}
 #wrap{position:relative;width:__W__px;height:__H__px}
 svg{position:absolute;left:0;top:0;touch-action:none;user-select:none}
 img{user-select:none;-webkit-user-drag:none}
 .pt{cursor:grab} .lbl{font:12px monospace;fill:#fff;paint-order:stroke;stroke:#000;stroke-width:3px}
</style>
<div id="bar">
 <b>Door outlines</b>
 <span>drag points · double-click a line to add one · right-click a point to remove it</span>
 <label><input type="checkbox" id="fill" checked> fill</label>
 <button id="reset">Reset</button> <button id="save">Save outlines</button>
 <span id="pos"></span>
</div>
<div id="wrap"><img src="data:image/png;base64,__IMG__" width="__W__" height="__H__">
<svg id="svg" width="__W__" height="__H__"></svg></div>
<script>
const S=__S__, Y0=__Y0__, Z1=__Z1__;
const start=__OUTLINES__;
let doors=JSON.parse(JSON.stringify(start));
const colors={front:"#ff3fb4",rear:"#ffb020"};   // pink / amber: clear on the blue paint
let drag=null;   // {name, i} while a point is being dragged
const svg=document.getElementById("svg"), NS="http://www.w3.org/2000/svg";
const toPx=([y,z])=>[(y-Y0)*S,(Z1-z)*S], toModel=(x,py)=>[+(x/S+Y0).toFixed(3),+(Z1-py/S).toFixed(3)];
function el(t,a){const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e}
function draw(){
 svg.innerHTML="";
 for(const name of ["front","rear"]){
  const pts=doors[name], px=pts.map(toPx), c=colors[name];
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
 document.getElementById("pos").textContent="y "+m[0].toFixed(2)+"  z "+m[1].toFixed(2);
 if(drag){doors[drag.name][drag.i]=m;redraw()}};
svg.onpointerup=svg.onpointercancel=e=>{if(drag){drag=null;svg.releasePointerCapture(e.pointerId);draw()}};
document.getElementById("fill").onchange=draw;
document.getElementById("reset").onclick=()=>{doors=JSON.parse(JSON.stringify(start));draw()};
document.getElementById("save").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(doors,null,1)],{type:"application/json"}));a.download="outlines.json";a.click()};
draw();
</script>
"""


def main(src, dst, outlines=None):
    if outlines:
        cv.load_outlines(outlines)
    verts, faces, face_mat, _ = cv.load_3ds(src)
    image, s = render(verts, faces, face_mat)
    doors = {"front": [list(p) for p in cv.FRONT_DOOR], "rear": [list(p) for p in cv.REAR_DOOR]}
    page = (PAGE.replace("__IMG__", base64.b64encode(image).decode())
            .replace("__W__", str(W)).replace("__H__", str(H)).replace("__S__", repr(s))
            .replace("__Y0__", repr(Y0)).replace("__Z1__", repr(Z1))
            .replace("__OUTLINES__", json.dumps(doors)))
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
