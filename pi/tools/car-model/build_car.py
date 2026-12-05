#!/usr/bin/env python3
"""Build the Car page model from two models (plan §14):

  - the shell: "2008 Ford Escape XLT" by ActsOfDoge (Sketchfab, glTF). Low-poly, and its triangles
    end on the real panel seams, so doors, hood and liftgate are picked out whole face by face;
  - the cabin: seats, dashboard and console from DMI's "Ford Escape Hybrid 2008" (.3ds), which
    lines up with the XLT within a centimeter or two at the axles.

The moving parts get thickness (an inner skin and edge walls), and the body gets painted jambs,
so open doors look solid. Output is the same part file convert3ds.py writes (see its docstring),
loaded by the shell from /data/escapi/car/escape.carparts.

    python3 -I build_car.py escape_split.glb "Ford Escape Hybrid 2008.3ds" escape.carparts
                            [--paint "#rrggbb"] [--no-thickness]

    python3 -I build_car.py dmi_split.glb escape.carparts --own-cabin

--own-cabin: the model brings its own interior (the DMI cut, edited in Blender): no second
cabin, no generated thickness or jambs (its doors already have depth); materials by the DMI's own
names (Body, Chrome, Glass... as in convert3ds.PALETTE; Blender's ".001" suffixes are fine).
Axes as the part file: y up, front towards -z, the car's left towards -x; meters or centimeters.

The shell model can be the XLT as downloaded (parts picked by the outlines below) or, better, as
split in Blender: objects named door_fl, door_fr, door_rl, door_rr, hood, liftgate, and glass or
liftgate_glass for the liftgate's flip-up glass (pieces may
add a suffix: "door_fl.glass", "door_fl.001"; a name starting with a part's, like
"liftgate_glass_hinge", goes with that part), exported as glTF/.glb. Tires keep their names
("tire..."); objects named REF_... (tracing guides) are ignored; everything else is the body.

Lamps that light up on the Car page are parts of their own, by object name:
  beam_l/_r (headlights: low and high beam), parking_l/_r, signal_l/_r (front turn signals),
  fog_l/_r, and anything ending in "_lamp": brake_l_lamp / brake_r_lamp (tail, brake and rear
  turn signal), reverse_l_lamp / reverse_r_lamp, liftgate_brake_lamp (the third brake light),
  and the interior lamps (map_lamp_l, passenger_dome_lamp, trunk_dome_lamp: any *_lamp or
  *_lamp_l/_r whose name has map, dome, cargo or trunk in it).
A lamp whose name starts with a moving part's ("liftgate_brake_lamp") swings with it. The rear
lenses brake_l/_r and reverse_l/_r are parts too. beam_l_ring / beam_r_ring (or _circ) mark where each
headlight's beam leaves the lamp (a ring round the lens): the beam starts there, at its size; the
ring itself isn't drawn;
reverse_* objects get the clear reverse lens color (ReverseLens) in place of the red, and a
"moonroof" object is glass (Glass).

Neither model may be committed (see README.md): their files and the output stay local.
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # works with python -I too
import convert3ds as cv  # noqa: E402

# ------------------------------------------------------------------ the XLT, part by part
# XLT coordinates: meters, y up, front towards -z, the car's right towards +x. The scene (and the
# part file) is the same in centimeters.

FRONT_DOOR = [(-0.46, 1.457), (0.19, 1.559), (0.199, 0.433), (-0.782, 0.433), (-0.828, 0.93),
              (-0.828, 1.068), (-0.675, 1.16)]                       # side view: (z, y)
REAR_DOOR = [(0.205, 1.56), (1.012, 1.56), (1.15, 1.145), (0.84, 0.92), (0.745, 0.66),
             (0.735, 0.433), (0.205, 0.433)]
HOOD = [(-0.635, -2.25), (0.634, -2.25), (0.698, -1.877), (0.677, -1.031), (-0.677, -1.031),
        (-0.698, -1.877)]                                             # top view: (x, z)
HOOD_MIN_Y = 0.93
LIFTGATE = [(0.570, 1.640), (-0.579, 1.640), (-0.645, 1.342), (-0.668, 1.187), (-0.645, 0.690),
            (0.636, 0.690), (0.669, 1.187), (0.636, 1.342)]           # back view: (x, y)
LIFTGATE_MIN_Z = 1.85
SIDE_X = 0.6           # door skin and glass are outboard of this
OUTER_X = 0.8          # handles and mirrors (in the chassis mesh) are outboard of this

THICK = {"door": 0.07, "hood": 0.04, "liftgate": 0.06}   # meters, inner skin offset
JAMB = 0.10                                               # depth of the body's door jambs

MATERIAL = {           # XLT node -> palette material (convert3ds.PALETTE)
    "paint_4": "Body", "chassis_3": "BlackPlastic", "glass_6": "Glass",
    "front lights_1": "Headlight", "rearlights_0": "TailLight", "logo_2": "Chrome", "badges_5": "Chrome",
}


def material(node, mat):
    """Palette material for a face: by the glTF material's name (kept through Blender), then by
    the XLT's original object name."""
    if mat in cv.PALETTE:                 # already one of our names
        return mat
    base = cv.english(mat)                # the DMI's French names, Blender's ".001" suffixes
    if base in cv.PALETTE:
        return base
    m = mat.lower()
    if "tire" in m: return "Tire"
    if "wheel" in m: return "Wheel"
    if "glass" in m: return "Glass"
    if "light_r" in m: return "TailLight"
    if "light_f" in m: return "Headlight"
    if "logo" in m or "lab" in m: return "Chrome"
    if m.startswith("mat_0005_body"): return "Body"          # the paint
    if m.startswith("mat_0004_body"): return "BlackPlastic" # chassis, trim
    return MATERIAL.get(node, "BlackPlastic")


def inside(poly, a, b):
    return cv.inside(poly, a, b)


PARTS = ("door_fl", "door_fr", "door_rl", "door_rr", "hood", "liftgate", "glass")
ALIASES = {"liftgate_glass": "glass"}             # the liftgate's flip-up glass
FRONT_LAMP = re.compile(r"^(beam|parking|signal|fog)_[lr]$")    # the whole object lights up
LENS = re.compile(r"^(brake|reverse)_[lr]$")                     # a rear lens, glowing with its lamp
TAIL_LAMPS = ("TailLight", "BrakeLight", "TailChrome", "ReverseLens")
RING = re.compile(r"^beam_[lr]_(ring|circ)$")   # where a headlight's beam leaves the lamp (not drawn)


def named_part(node):
    """A part from a Blender object name: "door_fl", "door_fl.glass", "hood.001", "liftgate_glass",
    a lamp ("beam_l", "brake_l_lamp", "liftgate_brake_lamp"), or "liftgate_glass_hinge" (-> glass)."""
    base = node.split(".")[0].lower()
    if re.search(r"_lamp(_[lr])?$", base) or FRONT_LAMP.match(base) or LENS.match(base) or RING.match(base):
        return base
    base = ALIASES.get(base, base)
    if base in PARTS:
        return base
    for name in sorted(list(PARTS) + list(ALIASES), key=len, reverse=True):
        if base.startswith(name + "_"):
            return ALIASES.get(name, name)
    return None


def assign(node, tri, by_name=False):
    """Which part a face of the XLT belongs to: by the object's name when the model was split in
    Blender, else by the outlines below."""
    c = [sum(p[k] for p in tri) / 3 for k in range(3)]
    if by_name:
        if node.lower().startswith("tire"):
            return "tire_" + ("f" if c[2] < 0 else "r") + ("r" if c[0] > 0 else "l")
        return named_part(node) or "body"
    if node.startswith("tire"):
        return "tire_" + ("f" if c[2] < 0 else "r") + ("r" if c[0] > 0 else "l")
    side = "r" if c[0] > 0 else "l"
    if (node in ("paint_4", "glass_6") and abs(c[0]) > SIDE_X) or \
            (node == "chassis_3" and abs(c[0]) > OUTER_X):
        if inside(FRONT_DOOR, c[2], c[1]):
            return "door_f" + side
        if inside(REAR_DOOR, c[2], c[1]):
            return "door_r" + side
    if node == "paint_4" and c[1] > HOOD_MIN_Y and inside(HOOD, c[0], c[2]):
        return "hood"
    if node in ("paint_4", "glass_6", "logo_2", "badges_5", "chassis_3") and c[2] > LIFTGATE_MIN_Z \
            and inside(LIFTGATE, c[0], c[1]):
        return "liftgate"
    return "body"


# ------------------------------------------------------------------ glTF reading
def load_gltf(path):
    """World-space triangles per node: [(node name, material name, [(p0, p1, p2)])]."""
    raw = open(path, "rb").read()
    if raw[:4] == b"glTF":                                   # .glb: JSON chunk, then BIN chunk
        jlen = struct.unpack_from("<I", raw, 12)[0]
        g = json.loads(raw[20:20 + jlen])
        blen = struct.unpack_from("<I", raw, 20 + jlen)[0] if len(raw) > 20 + jlen else 0
        glb_bin = raw[28 + jlen:28 + jlen + blen]
    else:
        g = json.loads(raw)
        glb_bin = b""
    base = os.path.dirname(path)
    bufs = [glb_bin if "uri" not in b else open(os.path.join(base, b["uri"]), "rb").read()
            for b in g["buffers"]]

    def acc(i):
        a = g["accessors"][i]
        bv = g["bufferViews"][a["bufferView"]]
        data = bufs[bv["buffer"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        comp = {5126: "f", 5125: "I", 5123: "H", 5121: "B"}[a["componentType"]]
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        stride = bv.get("byteStride", struct.calcsize("<" + comp) * n)
        return [struct.unpack_from("<" + comp * n, data, off + k * stride) for k in range(a["count"])]

    def matmul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

    def local(n):
        if "matrix" in n:
            m = n["matrix"]
            return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
        t = n.get("translation", [0, 0, 0])
        x, y, z, w = n.get("rotation", [0, 0, 0, 1])
        s = n.get("scale", [1, 1, 1])
        R = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
             [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
             [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
        return [[R[i][0] * s[0], R[i][1] * s[1], R[i][2] * s[2], t[i]] for i in range(3)] + [[0, 0, 0, 1]]

    out = []

    def walk(ni, M, name):
        n = g["nodes"][ni]
        M = matmul(M, local(n))
        nm = n.get("name", name)
        if "mesh" in n:
            for p in g["meshes"][n["mesh"]]["primitives"]:
                pos = [tuple(sum(M[i][k] * (q + (1,))[k] for k in range(4)) for i in range(3))
                       for q in acc(p["attributes"]["POSITION"])]
                idx = [i[0] for i in acc(p["indices"])] if "indices" in p else list(range(len(pos)))
                mat = g["materials"][p["material"]]["name"] if "material" in p else ""
                out.append((name if nm.startswith("Object_") else nm, mat,
                            [(pos[idx[k]], pos[idx[k + 1]], pos[idx[k + 2]]) for k in range(0, len(idx), 3)]))
        for c in n.get("children", []):
            walk(c, M, nm)

    eye = [[1 if i == j else 0 for j in range(4)] for i in range(4)]
    for r in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(r, eye, "")
    return out


# ------------------------------------------------------------------ geometry helpers
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def unit(a):
    l = math.sqrt(sum(x * x for x in a)) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)
def key(p): return (round(p[0], 4), round(p[1], 4), round(p[2], 4))


def boundary(tris):
    """Edges used by exactly one triangle of the set (the part's outline), oriented as in it."""
    count = defaultdict(int)
    for t in tris:
        for i in range(3):
            a, b = key(t[i]), key(t[(i + 1) % 3])
            count[(min(a, b), max(a, b))] += 1
    edges = []
    for t in tris:
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]
            ka, kb = key(a), key(b)
            if count[(min(ka, kb), max(ka, kb))] == 1:
                edges.append((a, b))
    return edges


def thicken(tris, offset):
    """Inner skin (the faces moved by `offset`, reversed) and walls along the outline."""
    inner = [tuple(tuple(p[k] + offset[k] for k in range(3)) for p in reversed(t)) for t in tris]
    walls = []
    for a, b in boundary(tris):
        a2 = tuple(a[k] + offset[k] for k in range(3))
        b2 = tuple(b[k] + offset[k] for k in range(3))
        walls += [(b, a, a2), (b, a2, b2)]
    return inner, walls


# ------------------------------------------------------------------ the cabin from the DMI model
def dmi_cabin(path, xlt_front_z, xlt_rear_z, xlt_axle_y):
    """Seats, dashboard and console from the DMI model, fitted into the XLT (meters)."""
    verts, faces, face_mat, _ = cv.load_3ds(path)
    ys = [v[1] for v in verts]
    sc = 4.43 / (max(ys) - min(ys))
    ground = min(v[2] for v in verts)
    tire = [verts[i] for fi, f in enumerate(faces) if face_mat[fi] == "Tire" for i in f]
    fz = sum(p[1] for p in tire if p[1] < 0) / max(1, sum(1 for p in tire if p[1] < 0)) * sc
    rz = sum(p[1] for p in tire if p[1] > 0) / max(1, sum(1 for p in tire if p[1] > 0)) * sc
    ay = (sum(p[2] for p in tire) / len(tire) - ground) * sc
    # scale along the car so the axles land on the XLT's, and lift to its axle height
    kz = (xlt_rear_z - xlt_front_z) / (rz - fz)
    def place(p):
        x, y, z = p
        zz = y * sc
        return (-x * sc, (z - ground) * sc + (xlt_axle_y - ay), xlt_front_z + (zz - fz) * kz)
    out = defaultdict(list)
    for fi, f in enumerate(faces):
        mat = face_mat[fi]
        c = [sum(verts[v][k] for v in f) / 3 for k in range(3)]
        # seats, plus the dashboard / console / floor trim well inside the doors
        if mat == "Seat" or (mat == "Interior" and abs(c[0]) < 1.45 and c[2] < 0.75):
            out[mat].append(tuple(place(verts[v]) for v in f))
    return out


# ------------------------------------------------------------------ main
def build(xlt_path, dmi_path, dst, own_cabin=False):
    model = load_gltf(xlt_path)
    # Reference objects (tracing guides such as REF_xlt_tail_l) are never part of the car
    refs = {n for n, _, _ in model if n.upper().startswith("REF_")}
    if refs:
        print("ignored reference objects:", ", ".join(sorted(refs)))
        model = [x for x in model if x[0] not in refs]
    # Units: the part file is centimeters; a model exported in centimeters (car ~440 long) is
    # brought to meters first.
    zs = [p[2] for _, _, ts in model for t in ts for p in t]
    if max(zs) - min(zs) > 50:
        model = [(n, m, [tuple(tuple(c / 100 for c in p) for p in t) for t in ts]) for n, m, ts in model]
        print("model in centimeters: scaled to meters")
    by_name = any(named_part(node) for node, _, _ in model)
    print("parts", "from object names (Blender split)" if by_name else "from the outlines")
    groups = defaultdict(list)          # (part, material) -> triangles (meters)
    paint_of = defaultdict(list)        # part -> its painted faces (for thickness)
    tires = {}
    for node, mat, tris in model:
        for t in tris:
            part = assign(node, t, by_name)
            m = material(node, mat)
            if node.lower().startswith("reverse") and m in TAIL_LAMPS:
                m = "ReverseLens"                # the reverse lens is clear, not red
            if node.lower().startswith("moonroof"):
                m = "Glass"                     # the moonroof is tinted glass, see-through
            groups[(part, m)].append(t)
            if m == "Body" and part != "body":
                paint_of[part].append(t)

    # Thickness for the moving parts, and painted jambs on the body round each door (skipped with
    # --no-thickness, if the parts were given thickness in Blender with Solidify)
    for part, tris in ([] if NO_THICKNESS or own_cabin else paint_of.items()):
        if part.startswith("door_"):
            sgn = 1 if part.endswith("r") else -1             # car's right is +x
            inner, walls = thicken(tris, (-sgn * THICK["door"], 0, 0))
            jamb_in, jamb = thicken(tris, (-sgn * JAMB, 0, 0))
            groups[("body", "Body")] += [tuple(reversed(t)) for t in jamb]
        elif part == "hood":
            inner, walls = thicken(tris, (0, -THICK["hood"], 0))
        elif part == "liftgate":
            inner, walls = thicken(tris, (0, 0, -THICK["liftgate"]))
        else:
            continue
        groups[(part, "Interior" if part.startswith("door_") else "BlackTrim")] += inner
        groups[(part, "Body")] += walls

    # The cabin (not when the model brings its own, like the DMI cut edited in Blender)
    tz = {}
    for node, mat, tris in model:
        if node.startswith("tire") and "tire" in mat:
            ps = [p for t in tris for p in t]
            tz[node] = (sum(p[2] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps))
    if not own_cabin:
        front_z = sum(z for z, _ in tz.values() if z < 0) / 2
        rear_z = sum(z for z, _ in tz.values() if z > 0) / 2
        axle_y = sum(y for _, y in tz.values()) / len(tz)
        for mat, tris in dmi_cabin(dmi_path, front_z, rear_z, axle_y).items():
            groups[("body", mat)] += tris

    # Pivots (cm), as convert3ds.py: doors on their skin's front edge, liftgate on its top edge,
    # the liftgate glass on its top edge, hood on its rear edge, front lamps on their front face
# (the headlight beams start there), tires at their centers.
    def pts(part, mat=None):
        return [tuple(c * 100 for c in p) for (pt, m), ts in groups.items()
                if pt == part and (mat is None or m == mat) for t in ts for p in t]
    pivots = {"body": (0.0, 0.0, 0.0)}
    for part in {p for p, _ in groups}:
        if part == "body":
            continue
        ps = pts(part)
        mn = [min(p[k] for p in ps) for k in range(3)]
        mx = [max(p[k] for p in ps) for k in range(3)]
        mid = [(mn[k] + mx[k]) / 2 for k in range(3)]
        if part.startswith("door_"):
            skin = pts(part, "Body") or ps
            front = min(p[2] for p in skin)
            near = [p for p in skin if p[2] < front + 15] or skin
            x = max(p[0] for p in near) if part.endswith("r") else min(p[0] for p in near)
            pivots[part] = (x, mid[1], front)
        elif part in ("liftgate", "glass"):
            top = [p for p in ps if p[1] > mx[1] - 4]
            pivots[part] = (0.0, mx[1], min(p[2] for p in top))
        elif part == "hood":
            pivots[part] = (0.0, mx[1], mx[2])
        elif FRONT_LAMP.match(part):
            pivots[part] = (mid[0], mid[1], mn[2])     # its front face: where the light comes out
        else:
            pivots[part] = tuple(mid)

    # Write the part file, with smooth normals within each (part, material) group
    with open(dst, "wb") as out:
        out.write(b"ESCPART1")
        out.write(struct.pack("<I", len(groups)))
        for (part, mat), tris in sorted(groups.items()):
            r, g, b, a = cv.rgba(cv.PALETTE.get(mat) or cv.PAINT) if mat in cv.PALETTE else (0.6, 0.6, 0.6, 1)
            px, py, pz = pivots[part]
            fn = [unit(cross(sub(t[1], t[0]), sub(t[2], t[0]))) for t in tris]
            at = defaultdict(list)
            for i, t in enumerate(tris):
                for p in t:
                    at[key(p)].append(i)
            lim = math.cos(math.radians(35))
            verts = []
            for i, t in enumerate(tris):
                for p in t:
                    acc = [0.0, 0.0, 0.0]
                    for j in at[key(p)]:
                        if sum(fn[i][k] * fn[j][k] for k in range(3)) >= lim:
                            acc = [acc[k] + fn[j][k] for k in range(3)]
                    n = unit(acc)
                    verts.append((p[0] * 100 - px, p[1] * 100 - py, p[2] * 100 - pz) + n)
            out.write(part.encode()[:23].ljust(24, b"\0"))
            out.write(mat.encode()[:23].ljust(24, b"\0"))
            out.write(struct.pack("<4f3fI", r, g, b, a, px, py, pz, len(verts)))
            for v in verts:
                out.write(struct.pack("<6f", *v))
    counts = defaultdict(int)
    for (part, _), ts in groups.items():
        counts[part] += len(ts)
    for part in sorted(counts):
        print(f"{part:<10} {counts[part]:>6} faces  pivot {tuple(round(c, 1) for c in pivots[part])}")
    print("->", dst)


NO_THICKNESS = False

if __name__ == "__main__":
    args = sys.argv[1:]
    own = "--own-cabin" in args
    if own:
        args.remove("--own-cabin")
    if "--no-thickness" in args:
        args.remove("--no-thickness")
        NO_THICKNESS = True
    if "--paint" in args:
        i = args.index("--paint")
        cv.PAINT = args[i + 1]
        del args[i:i + 2]
    if own and len(args) == 2:
        build(args[0], None, args[1], own_cabin=True)
    elif len(args) == 3:
        build(*args, own_cabin=own)
    else:
        sys.exit(__doc__)
