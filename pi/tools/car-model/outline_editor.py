#!/usr/bin/env python3
"""Make an outline editor for the Car page model's moving parts: one HTML file for a browser.

    python -I outline_editor.py "Ford Escape Hybrid 2008.3ds" editor.html [outlines.json]
                                [--paint "#rrggbb"]

Three views of the painted model, and a live 3D preview of the cut: Side (doors, plus where the liftgate and hood wrap round the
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
        if mat in ("Interior", "Seat"):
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


def mesh_payload(verts, faces, face_mat):
    """The model's triangles for the in-browser 3D preview, plus the cut's constants."""
    keep = [i for i, m in enumerate(face_mat) if m != "Seat"]
    mats = sorted({face_mat[i] for i in keep})
    index = {m: k for k, m in enumerate(mats)}
    pos = bytearray()
    for i in keep:
        for v in faces[i]:
            pos += struct.pack("<3f", *verts[v])
    colors = {m: list(cv.rgba(cv.PALETTE.get(m) or cv.PAINT)[:3]) if m in cv.PALETTE
              else [0.6, 0.6, 0.6] for m in mats}
    return {
        "pos": base64.b64encode(bytes(pos)).decode(),
        "mat": base64.b64encode(bytes(index[face_mat[i]] for i in keep)).decode(),
        "mats": mats, "colors": colors,
        "k": {"part_mats": sorted(cv.PART_MATS), "side_x": cv.SIDE_X,
              "liftgate_from_y": cv.LIFTGATE_FROM_Y, "hood_lip_y": cv.HOOD_LIP_Y,
              "top_z": cv.TOP_Z, "door_inner_x": cv.DOOR_INNER_X,
              "dash_y": cv.DASH_Y, "dash_inner_x": cv.DASH_INNER_X,
              "card_inner_x": cv.CARD_INNER_X, "belt_z": cv.BELT_Z, "b_pillar_y": cv.B_PILLAR_Y,
              "liftgate_inner_y": cv.LIFTGATE_INNER_Y, "hood_inner_z": cv.HOOD_INNER_Z,
              "mirror_y": cv.MIRROR_Y, "mirror_z": cv.MIRROR_Z, "mirror_x": cv.MIRROR_X,
              "mirror_far_x": cv.MIRROR_FAR_X},
    }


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
 #p3{position:fixed;right:10px;bottom:10px;background:#1b1c22;border:1px solid #445;border-radius:6px;
     box-shadow:0 4px 20px #000a;z-index:5}
 #p3bar{padding:4px 8px;font-size:12px;display:flex;gap:8px;align-items:center;cursor:move}
 #p3bar button{padding:2px 8px}
 #gl{display:block;cursor:grab}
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
<div id="p3">
 <div id="p3bar" title="drag here to move this panel"><b>⠿ 3D</b> drag: turn · wheel: zoom ·
  <label><input type="checkbox" id="open3"> open parts</label>
  <label><input type="checkbox" id="paint3"> paint colors</label>
  <button id="hide3">hide</button></div>
 <canvas id="gl" width="460" height="340"></canvas>
</div>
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
   ln.ondblclick=e=>{const r=svg.getBoundingClientRect();pts.splice(i+1,0,toModel(e.clientX-r.left,e.clientY-r.top));draw();recut3()};
   svg.append(ln)});
  px.forEach((p,i)=>{
   const dot=el("circle",{cx:p[0],cy:p[1],r:8,fill:c,stroke:"#000","stroke-width":2,class:"pt"});
   dot.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();drag={name,i};svg.setPointerCapture(e.pointerId)};
   dot.oncontextmenu=e=>{e.preventDefault();if(pts.length>3){pts.splice(i,1);draw();recut3()}};
   svg.append(dot);
   const t=el("text",{x:p[0]+9,y:p[1]-9,class:"lbl"});t.textContent=pts[i][0].toFixed(2)+", "+pts[i][1].toFixed(2);svg.append(t)});
 }
}
// The drag lives on the svg, which is never redrawn, so redrawing the points can't end it.
let pending=null;function redraw(){if(!pending)pending=requestAnimationFrame(()=>{pending=null;draw()})}
svg.onpointermove=e=>{const r=svg.getBoundingClientRect(),m=toModel(e.clientX-r.left,e.clientY-r.top);
 document.getElementById("pos").textContent=m[0].toFixed(2)+", "+m[1].toFixed(2);
 if(drag){outlines[drag.name][drag.i]=m;redraw();recut3()}};
svg.onpointerup=svg.onpointercancel=e=>{if(drag){drag=null;svg.releasePointerCapture(e.pointerId);draw();recut3()}};
document.getElementById("fill").onchange=draw;
document.getElementById("reset").onclick=()=>{for(const n of V().parts)outlines[n]=JSON.parse(JSON.stringify(start[n]));draw();recut3()};
document.getElementById("save").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(outlines,null,1)],{type:"application/json"}));a.download="outlines.json";a.click()};
show();

// ---------------------------------------------------------------- 3D preview with a live cut
// The cut is the same as convert3ds.py's (kept in step by hand: same routing and constants).
const M=__MESH__;
const B64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
const POS=new Float32Array(B64(M.pos).buffer), MAT=B64(M.mat);
const K=M.k, PARTMATS=new Set(K.part_mats), NF=MAT.length;
const PARTCOL={body:[0.55,0.57,0.62],door_fl:[1,0.25,0.7],door_fr:[1,0.25,0.7],door_rl:[1,0.69,0.12],
 door_rr:[1,0.69,0.12],liftgate:[0.25,0.88,1],hood:[0.63,1,0.25],
 tire_fl:[0.12,0.12,0.12],tire_fr:[0.12,0.12,0.12],tire_rl:[0.12,0.12,0.12],tire_rr:[0.12,0.12,0.12]};
function inside(poly,y,z){let hit=false;for(let i=0;i<poly.length;i++){const[y1,z1]=poly[i],[y2,z2]=poly[(i+1)%poly.length];
 if((z1>z)!==(z2>z)&&y<y1+(z-z1)*(y2-y1)/(z2-z1))hit=!hit}return hit}
function split(pc,a,b,u,v){const side=p=>(b[0]-a[0])*(p[v]-a[1])-(b[1]-a[1])*(p[u]-a[0]);
 const ds=pc.map(side);if(ds.every(d=>d>=-1e-9)||ds.every(d=>d<=1e-9))return[pc];
 const L=[],R=[];for(let i=0;i<pc.length;i++){const p=pc[i],q=pc[(i+1)%pc.length],dp=ds[i],dq=ds[(i+1)%pc.length];
  (dp>=0?L:R).push(p);if((dp>0&&dq<0)||(dp<0&&dq>0)){const t=dp/(dp-dq);
   const m=[p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t,p[2]+(q[2]-p[2])*t];L.push(m);R.push(m)}}
 return[L,R].filter(x=>x.length>=3)}
function sliceBy(tri,polys,u,v){let pieces=[tri];
 for(const[,poly]of polys)for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length];
  const ly=Math.min(a[0],b[0])-1e-6,hy=Math.max(a[0],b[0])+1e-6,lz=Math.min(a[1],b[1])-1e-6,hz=Math.max(a[1],b[1])+1e-6;
  const nx=[];for(const pc of pieces){let mny=1e9,mxy=-1e9,mnz=1e9,mxz=-1e9;
   for(const p of pc){mny=Math.min(mny,p[u]);mxy=Math.max(mxy,p[u]);mnz=Math.min(mnz,p[v]);mxz=Math.max(mxz,p[v])}
   if(mxy<ly||mny>hy||mxz<lz||mnz>hz)nx.push(pc);else nx.push(...split(pc,a,b,u,v))}pieces=nx}
 const out=[];for(const pc of pieces){let cy=0,cz=0;for(const p of pc){cy+=p[u];cz+=p[v]}cy/=pc.length;cz/=pc.length;
  let which=null;for(const[n,poly]of polys)if(inside(poly,cy,cz)){which=n;break}
  for(let i=1;i<pc.length-1;i++)out.push([which,[pc[0],pc[i],pc[i+1]]])}return out}
function depth(mat,y){return mat!=="Interior"?K.door_inner_x:(y<K.dash_y?K.dash_inner_x:K.card_inner_x)}
function cut(){
 const o=outlines, parts={};
 const add=(n,t)=>{(parts[n]||(parts[n]=[])).push(t)};
 for(let f=0;f<NF;f++){
  const b=f*9,tri=[[POS[b],POS[b+1],POS[b+2]],[POS[b+3],POS[b+4],POS[b+5]],[POS[b+6],POS[b+7],POS[b+8]]];
  const mat=M.mats[MAT[f]];
  const c=[0,1,2].map(k=>(tri[0][k]+tri[1][k]+tri[2][k])/3);
  const e1=[0,1,2].map(k=>tri[1][k]-tri[0][k]),e2=[0,1,2].map(k=>tri[2][k]-tri[0][k]);
  let n=[e1[1]*e2[2]-e1[2]*e2[1],e1[2]*e2[0]-e1[0]*e2[2],e1[0]*e2[1]-e1[1]*e2[0]];
  const l=Math.hypot(...n)||1;n=n.map(x=>x/l);
  const big=Math.max(Math.abs(n[0]),Math.abs(n[1]),Math.abs(n[2]));
  const rest=mat==="Tire"?"tire_"+(c[1]<0?"f":"r")+(c[0]>0?"l":"r"):"body";
  const movable=!["Tire","Wheel","Seat","Underbody"].includes(mat)&&!["TailLight","BrakeLight","TailChrome","ReverseLens"].includes(mat)&&!mat.startsWith("Headlight");
  const side=c[0]>0?"l":"r";let res=null;
  const xs=tri.map(p=>Math.abs(p[0]));
  if(!movable||mat==="Seat")res=[[null,tri]];
  else if(K.mirror_y[0]<c[1]&&c[1]<K.mirror_y[1]&&K.mirror_z[0]<c[2]&&c[2]<K.mirror_z[1]&&
   (Math.abs(c[0])>K.mirror_far_x||((mat==="Mirror"||mat==="BlackPlastic")&&Math.abs(c[0])>K.mirror_x)))
   res=[["door_f"+side,tri]];
  else if(mat==="Interior"&&(c[2]>K.belt_z||(K.b_pillar_y[0]<c[1]&&c[1]<K.b_pillar_y[1])))res=[[null,tri]];
  else if(Math.max(...xs)>depth(mat,c[1])&&tri.some(p=>inside(o.front,p[1],p[2])||inside(o.rear,p[1],p[2]))){
   // cut exactly at the door's depth, as convert3ds.py
   const lim=depth(mat,c[1]), sx=side==="l"?1:-1;res=[];
   for(const pc of split(tri,[sx*lim,-100],[sx*lim,100],0,1)){
    const px=pc.reduce((a,p)=>a+Math.abs(p[0]),0)/pc.length;
    for(let i=1;i<pc.length-1;i++){const t=[pc[0],pc[i],pc[i+1]];
     if(px>lim)res.push(...sliceBy(t,[["door_f"+side,o.front],["door_r"+side,o.rear]],1,2));else res.push([null,t])}}}
  else if(Math.min(...tri.map(p=>p[1]))>K.liftgate_inner_y&&tri.some(p=>inside(o.liftgate,p[0],p[2])))
   res=sliceBy(tri,[["liftgate",o.liftgate]],0,2);
  else if(Math.min(...tri.map(p=>p[2]))>K.hood_inner_z&&Math.max(...tri.map(p=>p[2]))<K.top_z.hood[1]&&
   tri.some(p=>inside(o.hood,p[0],p[1])))res=sliceBy(tri,[["hood",o.hood]],0,1);
  else if(Math.abs(n[0])===big&&Math.abs(c[0])>K.side_x&&PARTMATS.has(mat))
   res=sliceBy(tri,[["door_f"+side,o.front],["door_r"+side,o.rear],["liftgate",o.liftgate_side],["hood",o.hood_side]],1,2);
  else if(n[1]===big&&c[1]>K.liftgate_from_y)res=sliceBy(tri,[["liftgate",o.liftgate]],0,2);
  else if(-n[1]===big&&PARTMATS.has(mat)&&c[1]<K.hood_lip_y)res=sliceBy(tri,[["hood",o.hood_side]],1,2);
  else if(n[2]===big&&PARTMATS.has(mat)){const z=c[2],ps=[];
   if(K.top_z.hood[0]<z&&z<K.top_z.hood[1])ps.push(["hood",o.hood]);
   if(K.top_z.liftgate[0]<z&&z<K.top_z.liftgate[1])ps.push(["liftgate",o.liftgate_top]);
   if(K.top_z.door[0]<z&&z<K.top_z.door[1])for(const d of["door_fl","door_fr","door_rl","door_rr"])ps.push([d,o[d+"_top"]]);
   res=ps.length?sliceBy(tri,ps,0,1):[[null,tri]]}
  else res=[[null,tri]];
  for(const[w,t]of res)add(w||rest,{t,mat})}
 return parts}
// hinges, as convert3ds.py: doors on their front edge, liftgate on its top edge, hood on its rear
function hinge(name,tris){let mn=[1e9,1e9,1e9],mx=[-1e9,-1e9,-1e9];
 for(const{t}of tris)for(const p of t)for(let k=0;k<3;k++){mn[k]=Math.min(mn[k],p[k]);mx[k]=Math.max(mx[k],p[k])}
 const mid=[0,1,2].map(k=>(mn[k]+mx[k])/2);
 if(name.startsWith("door_")){
  // on the door's own skin at its front edge (the mirror sticks out further), as convert3ds.py
  let skin=[];for(const{t,mat}of tris)if(mat==="Body")skin.push(...t);if(!skin.length)for(const{t}of tris)skin.push(...t);
  const front=Math.min(...skin.map(p=>p[1]));const near=skin.filter(p=>p[1]<front+0.45);
  const x=name.endsWith("l")?Math.max(...near.map(p=>p[0])):Math.min(...near.map(p=>p[0]));
  return{p:[x,front,mid[2]],axis:2,ang:name.endsWith("l")?-60:60}}
 if(name==="liftgate"){let y=1e9;for(const{t}of tris)for(const p of t)if(p[2]>mx[2]-0.12)y=Math.min(y,p[1]);return{p:[0,y,mx[2]],axis:0,ang:75}}
 if(name==="hood")return{p:[0,mx[1],mx[2]],axis:0,ang:-50};
 return null}
function rot(p,h,a){const r=a*Math.PI/180,c=Math.cos(r),s=Math.sin(r);const q=[p[0]-h.p[0],p[1]-h.p[1],p[2]-h.p[2]];
 let o;if(h.axis===2)o=[q[0]*c-q[1]*s,q[0]*s+q[1]*c,q[2]];else o=[q[0],q[1]*c-q[2]*s,q[1]*s+q[2]*c];
 return[o[0]+h.p[0],o[1]+h.p[1],o[2]+h.p[2]]}

const gl=document.getElementById("gl").getContext("webgl",{antialias:true});
const vs=`attribute vec3 p;attribute vec3 n;attribute vec3 c;uniform mat4 m;varying vec3 vn;varying vec3 vc;
 void main(){gl_Position=m*vec4(p,1.);vn=n;vc=c;}`;
const fs=`precision mediump float;varying vec3 vn;varying vec3 vc;
 void main(){vec3 l=normalize(vec3(.4,-.6,.8));float d=abs(dot(normalize(vn),l));gl_FragColor=vec4(vc*(.35+.75*d),1.);}`;
function sh(t,src){const x=gl.createShader(t);gl.shaderSource(x,src);gl.compileShader(x);return x}
const prog=gl.createProgram();gl.attachShader(prog,sh(gl.VERTEX_SHADER,vs));gl.attachShader(prog,sh(gl.FRAGMENT_SHADER,fs));
gl.linkProgram(prog);gl.useProgram(prog);
const buf=gl.createBuffer();let count=0;
const loc={p:gl.getAttribLocation(prog,"p"),n:gl.getAttribLocation(prog,"n"),c:gl.getAttribLocation(prog,"c"),m:gl.getUniformLocation(prog,"m")};
let parts={},yaw=-35,pitch=22,dist=17;
function build(){
 const open=document.getElementById("open3").checked, paint=document.getElementById("paint3").checked;
 const data=[];
 for(const name in parts){const h=open?hinge(name,parts[name]):null;
  for(const{t,mat}of parts[name]){let tt=h?t.map(p=>rot(p,h,h.ang)):t;
   const e1=[0,1,2].map(k=>tt[1][k]-tt[0][k]),e2=[0,1,2].map(k=>tt[2][k]-tt[0][k]);
   const n=[e1[1]*e2[2]-e1[2]*e2[1],e1[2]*e2[0]-e1[0]*e2[2],e1[0]*e2[1]-e1[1]*e2[0]];
   const col=paint?(M.colors[mat]||[.6,.6,.6]).map((x,i)=>name==="body"?x:x*0.6+(PARTCOL[name]||[1,1,1])[i]*0.4):(PARTCOL[name]||[.6,.6,.6]);
   for(const p of tt)data.push(p[0],p[1],p[2],n[0],n[1],n[2],col[0],col[1],col[2])}}
 gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);count=data.length/9;render3()}
function mat4mul(a,b){const r=new Float32Array(16);for(let i=0;i<4;i++)for(let j=0;j<4;j++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+j]*b[i*4+k];r[i*4+j]=s}return r}
function render3(){
 const cv=gl.canvas;gl.viewport(0,0,cv.width,cv.height);gl.clearColor(.08,.08,.1,1);gl.enable(gl.DEPTH_TEST);
 gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 const y=yaw*Math.PI/180,p=-pitch*Math.PI/180;   // positive pitch looks down on the car
 // view: orbit around the car (z up), then perspective
 const cy=Math.cos(y),sy=Math.sin(y),cp=Math.cos(p),sp=Math.sin(p);
 const rz=new Float32Array([cy,-sy*cp,sy*sp,0, sy,cy*cp,-cy*sp,0, 0,sp,cp,0, 0,0,0,1]);
 const view=new Float32Array([1,0,0,0, 0,0,-1,0, 0,1,0,0, 0,0,-dist,1]);
 const f=1/Math.tan(0.35),asp=cv.width/cv.height,nr=1,fr=100;
 const proj=new Float32Array([f/asp,0,0,0, 0,f,0,0, 0,0,(fr+nr)/(nr-fr),-1, 0,0,2*fr*nr/(nr-fr),0]);
 gl.uniformMatrix4fv(loc.m,false,mat4mul(proj,mat4mul(view,rz)));
 gl.bindBuffer(gl.ARRAY_BUFFER,buf);
 gl.enableVertexAttribArray(loc.p);gl.vertexAttribPointer(loc.p,3,gl.FLOAT,false,36,0);
 gl.enableVertexAttribArray(loc.n);gl.vertexAttribPointer(loc.n,3,gl.FLOAT,false,36,12);
 gl.enableVertexAttribArray(loc.c);gl.vertexAttribPointer(loc.c,3,gl.FLOAT,false,36,24);
 gl.drawArrays(gl.TRIANGLES,0,count)}
let recut=null;function recut3(){clearTimeout(recut);recut=setTimeout(()=>{parts=cut();build()},120)}
const glc=document.getElementById("gl");let spin=null;
glc.onpointerdown=e=>{spin=[e.clientX,e.clientY];glc.setPointerCapture(e.pointerId)};
glc.onpointermove=e=>{if(!spin)return;yaw+=(e.clientX-spin[0])*0.5;pitch=Math.max(-85,Math.min(85,pitch+(e.clientY-spin[1])*0.5));spin=[e.clientX,e.clientY];render3()};
glc.onpointerup=()=>{spin=null};
glc.onwheel=e=>{e.preventDefault();dist=Math.max(6,Math.min(40,dist*(e.deltaY>0?1.1:0.9)));render3()};
document.getElementById("open3").onchange=build;document.getElementById("paint3").onchange=build;
document.getElementById("hide3").onclick=()=>{const g=document.getElementById("gl");const h=g.style.display==="none";
 g.style.display=h?"block":"none";document.getElementById("hide3").textContent=h?"hide":"show"};
parts=cut();build();
// Move the 3D panel by dragging its title bar
(()=>{const panel=document.getElementById("p3"),bar=document.getElementById("p3bar");let d=null;
 bar.onpointerdown=e=>{if(e.target.tagName==="INPUT"||e.target.tagName==="BUTTON")return;
  const r=panel.getBoundingClientRect();d=[e.clientX-r.left,e.clientY-r.top];bar.setPointerCapture(e.pointerId)};
 bar.onpointermove=e=>{if(!d)return;panel.style.left=(e.clientX-d[0])+"px";panel.style.top=(e.clientY-d[1])+"px";
  panel.style.right="auto";panel.style.bottom="auto"};
 bar.onpointerup=()=>{d=null}})();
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
            .replace("__MESH__", json.dumps(mesh_payload(verts, faces, face_mat)))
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
