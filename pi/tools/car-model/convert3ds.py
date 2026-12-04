#!/usr/bin/env python3
"""Turn a .3ds car model into EscaPi's part file for the Car page (plan §14).

    python3 -I convert3ds.py "Ford Escape Hybrid 2008.3ds" escape.carparts

Cuts the one merged mesh into parts the shell animates: body, door_fl/fr/rl/rr, liftgate, hood,
tyre_fl/fr/rl/rr, each with its hinge (pivot) and split by material. The REGIONS below are tuned
for the DMI "Ford Escape Hybrid 2008" model; another model needs its own numbers.

The model itself is not ours to share (see its readme): keep the input and the output out of
the repo. On the Pi the output goes to /data/escapi/car/escape.carparts.

Output (little-endian):
  "ESCPART1", u32 entry count, then per entry:
    char[24] part, char[24] material, f32[4] rgba, f32[3] pivot (scene cm), u32 vertex count,
    vertex count x (f32[3] position relative to the pivot, f32[3] normal)
Scene axes: centimetres, ground at y=0, front towards -Z, left towards -X (as CarModel.qml).
"""

from __future__ import annotations

import math
import struct
import sys
from collections import defaultdict

LENGTH_CM = 442.0          # 2008-12 Escape Hybrid, bumper to bumper


# --- .3ds reading -------------------------------------------------------------------------

def load_3ds(path):
    data = open(path, "rb").read()

    def chunks(s, e):
        while s + 6 <= e:
            cid, ln = struct.unpack_from("<HI", data, s)
            if ln < 6:
                break
            yield cid, s + 6, s + ln
            s += ln

    def cstr(a):
        return data[a:data.index(b"\0", a)].decode("latin1")

    verts, faces, face_mat, colors = [], [], [], {}

    def color(a, b):
        for c, a2, b2 in chunks(a, b):
            if c == 0x0011:
                return tuple(x / 255 for x in data[a2:a2 + 3])
            if c == 0x0010:
                return struct.unpack_from("<3f", data, a2)
        return None

    def walk(s, e):
        for cid, a, b in chunks(s, e):
            if cid in (0x4D4D, 0x3D3D):
                walk(a, b)
            elif cid == 0xAFFF:
                name, diffuse = None, None
                for c2, a2, b2 in chunks(a, b):
                    if c2 == 0xA000:
                        name = cstr(a2)
                    elif c2 == 0xA020:
                        diffuse = color(a2, b2)
                if name:
                    colors[name] = diffuse or (0.6, 0.6, 0.6)
            elif cid == 0x4000:
                walk(a + len(cstr(a)) + 1, b)
            elif cid == 0x4100:
                base = len(verts)
                for c2, a2, b2 in chunks(a, b):
                    if c2 == 0x4110:
                        n = struct.unpack_from("<H", data, a2)[0]
                        verts.extend(struct.unpack_from("<3f", data, a2 + 2 + 12 * i)
                                     for i in range(n))
                    elif c2 == 0x4120:
                        nf = struct.unpack_from("<H", data, a2)[0]
                        f0 = len(faces)
                        for i in range(nf):
                            x, y, z = struct.unpack_from("<3H", data, a2 + 2 + 8 * i)
                            faces.append((base + x, base + y, base + z))
                            face_mat.append("")
                        for c3, a3, b3 in chunks(a2 + 2 + 8 * nf, b2):
                            if c3 == 0x4130:
                                name = cstr(a3)
                                p = a3 + len(name) + 1
                                k = struct.unpack_from("<H", data, p)[0]
                                for i in range(k):
                                    face_mat[f0 + struct.unpack_from("<H", data, p + 2 + 2 * i)[0]] = name
    walk(0, len(data))
    return verts, faces, face_mat, colors


# --- geometry helpers ---------------------------------------------------------------------

def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b): return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])
def norm(a):
    l = math.sqrt(a[0]**2 + a[1]**2 + a[2]**2) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


def to_scene(p, scale, ground):
    """Model (x right-hand: left is +x, front is -y, up z) -> scene cm (left -X, up Y, front -Z)."""
    x, y, z = p
    return (-x * scale, (z - ground) * scale, y * scale)


# --- the cut ------------------------------------------------------------------------------
# In model units (front -y, left +x, up z). Door spans run between the wheel arches and the
# B-pillar; sides are the faces that point sideways and sit near the body's flank.

FRONT_DOOR_Y = (-2.75, 0.02)
REAR_DOOR_Y = (0.02, 2.45)
DOOR_Z = (-1.95, 1.62)
SIDE_X = 1.85              # |x| beyond this, facing sideways = door skin or door glass
LIFTGATE_Y = 5.35          # behind this, above the bumper, facing rearwards
LIFTGATE_Z = -0.95
HOOD_Y = (-6.6, -2.55)     # in front of the windscreen base
HOOD_Z = (-0.05, 0.6)      # between these, facing up (the antenna rises above)
PART_MATS = {"Body", "Vitre", "Vitre_ar", "Vitre_noir", "Chrome", "Partie_noir", "Plastique_noir",
             "Body_Text_noir", "Miroir"}


def classify(centre, normal, mat, tyre_of):
    x, y, z = centre
    nx, ny, nz = normal
    if mat == "Pneu":
        return tyre_of(centre)
    # Everything on the liftgate goes with it (glass, badges, plate, handle), except the lamps,
    # which are on the body sides.
    if y > LIFTGATE_Y and z > LIFTGATE_Z and ny > 0.35 and not mat.startswith("Feux"):
        return "liftgate"
    if mat not in PART_MATS:
        return "body"
    if abs(x) > SIDE_X and abs(nx) > 0.45 and DOOR_Z[0] < z < DOOR_Z[1]:
        side = "l" if x > 0 else "r"           # +x is the car's left
        if FRONT_DOOR_Y[0] < y < FRONT_DOOR_Y[1] and mat != "Miroir":
            return "door_f" + side
        if REAR_DOOR_Y[0] < y < REAR_DOOR_Y[1]:
            return "door_r" + side
    if HOOD_Y[0] < y < HOOD_Y[1] and HOOD_Z[0] < z < HOOD_Z[1] and nz > 0.55 and abs(x) < 2.5:
        return "hood"
    return "body"


def main(src, dst):
    verts, faces, face_mat, colors = load_3ds(src)
    ys = [v[1] for v in verts]
    scale = LENGTH_CM / (max(ys) - min(ys))
    ground = min(v[2] for v in verts)

    def tyre_of(c):
        return "tyre_" + ("f" if c[1] < 0 else "r") + ("l" if c[0] > 0 else "r")

    # Smooth normals: average the normals of faces meeting at a point, within 40 degrees.
    fn = [norm(cross(sub(verts[b], verts[a]), sub(verts[c], verts[a]))) for a, b, c in faces]
    at = defaultdict(list)
    for fi, f in enumerate(faces):
        for v in f:
            at[tuple(round(c, 4) for c in verts[v])].append(fi)
    cos_limit = math.cos(math.radians(40))

    def corner_normal(fi, v):
        n0 = fn[fi]
        acc = [0.0, 0.0, 0.0]
        for fj in at[tuple(round(c, 4) for c in verts[v])]:
            nj = fn[fj]
            if n0[0]*nj[0] + n0[1]*nj[1] + n0[2]*nj[2] >= cos_limit:
                acc = [acc[0] + nj[0], acc[1] + nj[1], acc[2] + nj[2]]
        return norm(acc)

    groups = defaultdict(list)          # (part, material) -> [(scene pos, scene normal)]
    for fi, f in enumerate(faces):
        centre = tuple(sum(verts[v][k] for v in f) / 3 for k in range(3))
        part = classify(centre, fn[fi], face_mat[fi], tyre_of)
        for v in f:
            n = corner_normal(fi, v)
            groups[(part, face_mat[fi])].append(
                (to_scene(verts[v], scale, ground), (-n[0], n[2], n[1])))

    # Pivots (scene cm): doors hinge on their front edge, the liftgate on its top edge, the hood
    # on its rear edge; tyres spin about their own centre.
    parts = defaultdict(list)
    for (part, _), vs in groups.items():
        parts[part].extend(p for p, _ in vs)

    def box(part):
        ps = parts[part]
        return [min(p[k] for p in ps) for k in range(3)], [max(p[k] for p in ps) for k in range(3)]

    pivots = {"body": (0.0, 0.0, 0.0)}
    for part in parts:
        if part == "body":
            continue
        mn, mx = box(part)
        mid = [(mn[k] + mx[k]) / 2 for k in range(3)]
        if part.startswith("door_"):
            side_x = mn[0] if part.endswith("l") else mx[0]     # outer face
            pivots[part] = (side_x, mid[1], mn[2])              # front edge (scene -Z)
        elif part == "liftgate":
            pivots[part] = (0.0, mx[1], mn[2])                  # top, front-most edge
        elif part == "hood":
            pivots[part] = (0.0, mx[1], mx[2])                  # rear edge (towards +Z)
        else:
            pivots[part] = tuple(mid)

    with open(dst, "wb") as out:
        out.write(b"ESCPART1")
        out.write(struct.pack("<I", len(groups)))
        for (part, mat), vs in sorted(groups.items()):
            r, g, b = colors.get(mat, (0.6, 0.6, 0.6))
            alpha = 0.55 if mat.startswith("Vitre") or mat == "Phare_vitre" else 1.0
            px, py, pz = pivots[part]
            out.write(part.encode()[:23].ljust(24, b"\0"))
            out.write(mat.encode()[:23].ljust(24, b"\0"))
            out.write(struct.pack("<4f3fI", r, g, b, alpha, px, py, pz, len(vs)))
            for (x, y, z), (nx, ny, nz) in vs:
                out.write(struct.pack("<6f", x - px, y - py, z - pz, nx, ny, nz))
    counts = defaultdict(int)
    for (part, _), vs in groups.items():
        counts[part] += len(vs) // 3
    for part in sorted(counts):
        print(f"{part:<10} {counts[part]:>6} faces  pivot {tuple(round(c, 1) for c in pivots[part])}")
    print(f"scale {scale:.1f} cm/unit -> {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
