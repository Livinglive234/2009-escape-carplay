#!/usr/bin/env python3
"""Turn a .3ds car model into EscaPi's part file for the Car page (plan §14).

    python3 -I convert3ds.py "Ford Escape Hybrid 2008.3ds" escape.carparts [outlines.json]
                             [--paint "#rrggbb"]

Cuts the one merged mesh into parts the shell animates: body, door_fl/fr/rl/rr, liftgate, hood,
tire_fl/fr/rl/rr, each with its hinge (pivot) and split by material. The REGIONS below are tuned
for the DMI "Ford Escape Hybrid 2008" model; another model needs its own numbers.

The model itself is not ours to share (see its readme): keep the input and the output out of
the repo. On the Pi the output goes to /data/escapi/car/escape.carparts.

Output (little-endian):
  "ESCPART1", u32 entry count, then per entry:
    char[24] part, char[24] material, f32[4] rgba, f32[3] pivot (scene cm), u32 vertex count,
    vertex count x (f32[3] position relative to the pivot, f32[3] normal)
Scene axes: centimeters, ground at y=0, front towards -Z, left towards -X (as CarModel.qml).
"""

from __future__ import annotations

import math
import struct
import sys
from collections import defaultdict

LENGTH_CM = 442.0          # 2008-12 Escape Hybrid, bumper to bumper

# Colors per material (the file's own are dull placeholders). PAINT is the body color: set it
# to the car's with --paint. Alpha below 1 is see-through (glass, lamp lenses).
PAINT = "#98b0c6"          # Light Ice Blue Metallic, matched to photos of the car (the gray-blue it is)
PALETTE = {
    "Body": None,                       # the paint
    "Chrome": "#cfd3d8", "Aluminum": "#b4b9bf", "Metal": "#9aa0a6", "Wheel": "#c2c6cc",
    "BlackPlastic": "#4a4e54", "BlackTrim": "#141516", "BlackBadge": "#1c1d1f",
    "Grille": "#2a2c2e", "Mirror": "#8a9098", "Underbody": "#202122",
    "Tire": "#151515", "Interior": "#bdb7aa", "Seat": "#b4b1aa",   # stone cloth and trim
    "Glass": "#1a2630e6", "RearGlass": "#10161cee", "TintedGlass": "#10161cee",
    "Headlight": "#d6dade", "HeadlightLens": "#e8eef460", "AmberLens": "#f09a2a",
    "TailLight": "#b5121b", "BrakeLight": "#c8101c", "TailChrome": "#cfd3d8", "ReverseLens": "#e4e8ec",
    "FordBlue": "#1b3c8f", "FordWhite": "#f2f2f2", "HybridGreen": "#2f8a4a",
    "Plate": "#f2f2f2", "PlateRear": "#f2f2f2",
}


DMI_NAMES = {   # the DMI model's own (French) material names -> ours
    "Metal_alu": "Aluminum",
    "Jante": "Wheel",
    "Plastique_noir": "BlackPlastic",
    "Partie_noir": "BlackTrim",
    "Body_Text_noir": "BlackBadge",
    "Miroir": "Mirror",
    "Dessous": "Underbody",
    "Pneu": "Tire",
    "Interieur": "Interior",
    "Siege": "Seat",
    "Vitre_ar": "RearGlass",
    "Vitre_noir": "TintedGlass",
    "Vitre": "Glass",
    "Phare_vitre": "HeadlightLens",
    "Phare_orange": "AmberLens",
    "Phare": "Headlight",
    "Feux_ar": "TailLight",
    "Feux_stop": "BrakeLight",
    "Feux_chrome": "TailChrome",
    "Feux_recul": "ReverseLens",
    "FORD_bleu": "FordBlue",
    "FORD_blanc": "FordWhite",
    "Logo_vert": "HybridGreen",
    "Plaque_b": "PlateRear",
    "Plaque": "Plate",
}


def english(name):
    """Our material name for one of the model's (Blender's \".001\" suffixes kept off)."""
    base = name.split(".")[0]
    return DMI_NAMES.get(base, base)


def rgba(hexcolor):
    h = hexcolor.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255 for i in range(0, len(h), 2)]
    return tuple(vals + [1.0] * (4 - len(vals)))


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
    face_mat = [english(m) if m else m for m in face_mat]          # our names from here on
    colors = {english(k): v for k, v in colors.items()}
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

# Door outlines in the side view, (y, z) in model units, set with outline_editor.html along where
# the real seams are: the A-pillar and window frame, the B-pillar, the sill, the wheel arches. Both
# sides use the same outline. Triangles are sliced exactly along these lines.
FRONT_DOOR = [(-0.877, 1.592), (-0.222, 1.698), (0.85, 1.769), (0.779, 1.406), (0.717, 0.936),
              (0.655, 0.387), (0.584, -0.153), (0.54, -0.676), (0.549, -1.181), (0.593, -1.677),
              (-2.285, -1.703), (-2.312, -1.322), (-2.48, -0.906), (-2.489, -0.392),
              (-2.48, 0.131), (-2.43, 0.36), (-2.1, 0.658), (-1.701, 0.954), (-1.223, 1.37)]
REAR_DOOR = [(0.841, 1.778), (2.534, 1.794), (2.687, 1.725), (2.864, 1.502), (3.004, 1.248),
             (3.144, 1.001), (3.245, 0.772), (3.366, 0.525), (3.391, 0.131), (3.378, -0.37),
             (3.277, -0.445), (3.038, -0.561), (2.834, -0.72), (2.63, -0.924), (2.497, -1.136),
             (2.382, -1.411), (2.311, -1.659), (0.584, -1.677), (0.54, -1.181), (0.54, -0.685),
             (0.584, -0.153), (0.646, 0.387), (0.717, 0.936), (0.779, 1.406)]
SIDE_X = 1.5               # door skin and glass are outboard of this
SIDE_NX = 0.3              # and face at least this much sideways
# Volumes: each part takes everything within its thickness, whatever way it faces (inner trim,
# edges, the underside): doors outboard of DOOR_INNER_X inside their side outline, the liftgate
# behind LIFTGATE_INNER_Y inside its back outline, the hood above HOOD_INNER_Z inside its top
# outline. Seats never move.
DOOR_INNER_X = 1.65
# Interior trim (one shell in this model: door cards, pillars, side walls) has its own rules:
# the door card goes with the door down to CARD_INNER_X; above the beltline it's the A- and
# B-pillars and roof edge, and between the doors it's the B-pillar, which stay; ahead of DASH_Y
# the dashboard reaches out to DASH_INNER_X, so the door only takes what's outboard of that.
CARD_INNER_X = 1.45
BELT_Z = 0.5
B_PILLAR_Y = (0.45, 0.95)
DASH_Y = -2.0
DASH_INNER_X = 2.3
LIFTGATE_INNER_Y = 5.55
HOOD_INNER_Z = 0.0
# The outside mirrors go whole with their front door: mirror glass and housing beyond MIRROR_X,
# or anything beyond MIRROR_FAR_X, in this box (y, z).
MIRROR_Y = (-2.4, -1.0)
MIRROR_Z = (0.3, 1.35)
MIRROR_X = 2.45
MIRROR_FAR_X = 2.75
# Liftgate outline seen from behind, (x, z): x is the car's left (+) / right (-). Faces behind
# LIFTGATE_FROM_Y that point rearwards are sliced along it (badges, plate and glass included).
LIFTGATE = [(-1.795, -0.932), (1.789, -0.941), (1.835, -0.67), (1.881, -0.445), (1.927, -0.096),
            (1.963, 0.171), (2.028, 0.327), (2.257, 0.354), (1.816, 1.521), (1.706, 1.788),
            (1.485, 1.871), (1.127, 1.898), (0.686, 1.898), (0.254, 1.907), (-0.16, 1.907),
            (-0.601, 1.898), (-0.996, 1.898), (-1.4, 1.852), (-1.676, 1.77), (-1.823, 1.43),
            (-2.292, 0.318), (-2.093, 0.319), (-1.979, 0.198), (-1.942, -0.059),
            (-1.896, -0.408), (-1.843, -0.717)]
LIFTGATE_FROM_Y = 4.8
# Where the liftgate and hood wrap round the sides: outlines in the side view, (y, z) as the doors.
# Side-facing faces are cut by these; the hood's front lip (facing forward) by HOOD_SIDE too.
LIFTGATE_SIDE = [(5.035, 1.843), (4.98, 1.926), (4.98, 1.999), (5.338, 1.926), (5.531, 1.623),
                 (5.779, 1.218), (5.972, 0.722), (6.064, 0.694), (6.055, 0.557), (6.165, 0.354),
                 (6.184, 0.161), (6.11, 0.097), (6.138, -0.151), (6.156, -0.307),
                 (6.202, -0.509), (6.358, -0.813), (6.294, -0.721), (6.11, -0.601),
                 (6.009, -0.5), (6.018, -0.206), (5.991, 0.115), (5.945, 0.327), (5.752, 0.364),
                 (5.504, 0.943), (5.311, 1.347)]
HOOD_SIDE = [(-5.781, 0.161), (-5.166, 0.226), (-4.568, 0.327), (-4.008, 0.382), (-3.594, 0.455),
             (-3.364, 0.474), (-3.162, 0.419), (-2.795, 0.382), (-4.421, 0.189), (-5.294, 0.024),
             (-5.496, -0.078), (-5.607, -0.16), (-6.011, -0.169), (-6.222, -0.142),
             (-6.039, 0.042)]
HOOD_LIP_Y = -5.2          # forward-facing faces ahead of this can be the hood's lip
# Hood outline seen from above, (x, y): y towards the front is negative. Upward faces in
# TOP_Z["hood"] are sliced along it.
HOOD = [(-1.318, -6.076), (-0.929, -6.163), (-0.152, -6.22), (0.51, -6.191), (1.172, -6.119),
        (1.518, -5.932), (2.036, -5.688), (2.079, -5.241), (2.122, -4.565), (2.151, -3.989),
        (2.137, -3.298), (2.151, -2.823), (1.921, -3.01), (1.388, -3.212), (0.856, -3.312),
        (0.136, -3.341), (-0.57, -3.327), (-1.188, -3.255), (-1.807, -3.068), (-2.153, -2.809),
        (-2.153, -3.312), (-2.153, -3.845), (-2.15, -4.5), (-2.124, -5.054), (-2.067, -5.63),
        (-1.793, -5.788)]
# Seen from above, (x, y): the parts' top surfaces. The car's left is +x.
LIFTGATE_TOP = [(-1.632, 4.999), (1.603, 4.977), (1.854, 5.28), (2.096, 5.548), (2.264, 5.757),
                (2.038, 5.866), (1.834, 5.942), (1.77, 6.031), (1.31, 6.108), (0.757, 6.15),
                (0.197, 6.167), (-0.59, 6.15), (-1.352, 6.1), (-1.829, 6.033), (-2.054, 5.916),
                (-2.296, 5.738), (-2.092, 5.556), (-1.899, 5.267)]
DOOR_TOPS = {
    "door_fl": [(2.203, -2.135), (2.292, -2.403), (2.531, -2.501), (2.531, -2.058), (3.051, -1.841),
                (2.988, -1.538), (2.51, -1.791), (2.545, -1.06), (2.573, 0.036), (2.573, 0.564),
                (2.334, 0.655), (1.872, 0.816), (1.846, -0.1), (1.872, -0.825), (2.063, -1.627)],
    "door_fr": [(-1.983, -1.114), (-2.253, -2.264), (-2.489, -2.521), (-2.574, -2.521),
                (-2.585, -2.071), (-3.035, -1.814), (-3.024, -1.621), (-2.992, -1.546),
                (-2.564, -1.696), (-2.585, -0.722), (-2.585, 0.575), (-2.457, 0.596),
                (-1.846, 0.789), (-1.878, 0.296), (-1.889, -0.582)],
    "door_rl": [(1.849, 0.809), (2.334, 0.669), (2.587, 0.542), (2.552, 1.379), (2.552, 2.11),
                (2.629, 2.539), (2.65, 3.417), (2.263, 3.333), (2.165, 3.199), (2.039, 3.01),
                (1.835, 2.644), (1.828, 2.426), (1.842, 1.519)],
    "door_rr": [(-1.835, 0.802), (-2.454, 0.591), (-2.615, 0.57), (-2.608, 1.287), (-2.601, 1.941),
                (-2.685, 3.389), (-2.299, 3.361), (-2.271, 3.312), (-2.039, 2.974), (-1.835, 2.595),
                (-1.835, 2.3), (-1.842, 1.73)],
}
# Height bands for the top view (z, model units): a top outline only takes faces in its band, so
# the roof above a door top, or the antenna above the hood, stays on the body.
TOP_Z = {"hood": (-1.0, 0.65), "liftgate": (-0.9, 2.3), "door": (-2.3, 1.9)}
PART_MATS = {"Body", "Glass", "RearGlass", "TintedGlass", "Chrome", "BlackTrim", "BlackPlastic",
             "BlackBadge", "Mirror"}


def classify(center, normal, mat, tire_of):
    x, y, z = center
    nx, ny, nz = normal
    if mat == "Tire":
        return tire_of(center)
    return "body"


def door_depth(mat, y):
    """How far inboard (|x|) a door reaches, for this material at this point along the car."""
    if mat != "Interior":
        return DOOR_INNER_X
    return DASH_INNER_X if y < DASH_Y else CARD_INNER_X


def inside(poly, y, z):
    """Point in polygon (even-odd), in one view's two coordinates."""
    hit = False
    for (y1, z1), (y2, z2) in zip(poly, poly[1:] + poly[:1]):
        if (z1 > z) != (z2 > z) and y < y1 + (z - z1) * (y2 - y1) / (z2 - z1):
            hit = not hit
    return hit


def split(piece, a, b, axes=(1, 2)):
    """Split a convex polygon (list of (pos, normal)) by the line through a-b in the view given
    by `axes` (model coordinate indices). Returns the pieces on each side (one or two)."""
    u, v = axes

    def side(p):
        return (b[0] - a[0]) * (p[0][v] - a[1]) - (b[1] - a[1]) * (p[0][u] - a[0])
    ds = [side(p) for p in piece]
    if all(d >= -1e-9 for d in ds) or all(d <= 1e-9 for d in ds):
        return [piece]
    left, right = [], []
    for i, p in enumerate(piece):
        q, dp, dq = piece[(i + 1) % len(piece)], ds[i], ds[(i + 1) % len(piece)]
        (left if dp >= 0 else right).append(p)
        if (dp > 0 and dq < 0) or (dp < 0 and dq > 0):
            t = dp / (dp - dq)
            mid = (tuple(p[0][k] + (q[0][k] - p[0][k]) * t for k in range(3)),
                   norm(tuple(p[1][k] + (q[1][k] - p[1][k]) * t for k in range(3))))
            left.append(mid)
            right.append(mid)
    return [x for x in (left, right) if len(x) >= 3]


def slice_by(corners, polys, axes):
    """Cut a triangle along every edge of the outlines in `polys` ({name: outline}) that it
    crosses, in the view given by `axes`; returns [(name or None, triangle)], each piece in
    one outline or none."""
    u, v = axes
    out = []
    pieces = [corners]
    for poly in polys.values():
        for a, b in zip(poly, poly[1:] + poly[:1]):
            lo_y, hi_y = min(a[0], b[0]) - 1e-6, max(a[0], b[0]) + 1e-6
            lo_z, hi_z = min(a[1], b[1]) - 1e-6, max(a[1], b[1]) + 1e-6
            nxt = []
            for pc in pieces:
                ys = [p[0][u] for p in pc]
                zs = [p[0][v] for p in pc]
                if max(ys) < lo_y or min(ys) > hi_y or max(zs) < lo_z or min(zs) > hi_z:
                    nxt.append(pc)                    # can't cross this edge
                else:
                    nxt.extend(split(pc, a, b, axes))
            pieces = nxt
    for pc in pieces:
        cy = sum(p[0][u] for p in pc) / len(pc)
        cz = sum(p[0][v] for p in pc) / len(pc)
        which = next((name for name, poly in polys.items() if inside(poly, cy, cz)), None)
        for i in range(1, len(pc) - 1):               # fan: the pieces are convex
            out.append((which, [pc[0], pc[i], pc[i + 1]]))
    return out


def load_outlines(path):
    """Door outlines saved by outline_editor.html: {"front": [[y, z], ...], "rear": [...]}."""
    import json
    global FRONT_DOOR, REAR_DOOR, LIFTGATE, HOOD, LIFTGATE_SIDE, HOOD_SIDE, LIFTGATE_TOP
    data = json.load(open(path))
    FRONT_DOOR = [tuple(p) for p in data.get("front", FRONT_DOOR)]
    REAR_DOOR = [tuple(p) for p in data.get("rear", REAR_DOOR)]
    LIFTGATE = [tuple(p) for p in data.get("liftgate", LIFTGATE)]
    HOOD = [tuple(p) for p in data.get("hood", HOOD)]
    LIFTGATE_SIDE = [tuple(p) for p in data.get("liftgate_side", LIFTGATE_SIDE)]
    HOOD_SIDE = [tuple(p) for p in data.get("hood_side", HOOD_SIDE)]
    LIFTGATE_TOP = [tuple(p) for p in data.get("liftgate_top", LIFTGATE_TOP)]
    for door in DOOR_TOPS:
        if door + "_top" in data:
            DOOR_TOPS[door] = [tuple(p) for p in data[door + "_top"]]


def main(src, dst, outlines=None):
    if outlines:
        load_outlines(outlines)
    verts, faces, face_mat, colors = load_3ds(src)
    ys = [v[1] for v in verts]
    scale = LENGTH_CM / (max(ys) - min(ys))
    ground = min(v[2] for v in verts)

    def tire_of(c):
        return "tire_" + ("f" if c[1] < 0 else "r") + ("l" if c[0] > 0 else "r")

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

    def emit(part, mat, tri):
        for pos, n in tri:
            groups[(part, mat)].append((to_scene(pos, scale, ground), (-n[0], n[2], n[1])))

    for fi, f in enumerate(faces):
        mat = face_mat[fi]
        center = tuple(sum(verts[v][k] for v in f) / 3 for k in range(3))
        corners = [(verts[v], corner_normal(fi, v)) for v in f]
        door_side = "l" if center[0] > 0 else "r"        # +x is the car's left
        rest = classify(center, fn[fi], mat, tire_of)
        nx, ny, nz = fn[fi]
        # Each face is cut in the view it faces: sideways -> side outlines, rearwards -> back,
        # forwards -> side (the hood's lip), upwards -> top. Lamps stay on the body.
        nx, ny, nz = fn[fi]
        big = max(abs(nx), abs(ny), abs(nz))
        # Interior trim can move (door cards), within the volume rules below; seats never do.
        movable = mat not in ("Tire", "Wheel", "Seat", "Underbody") and \
            mat not in ("TailLight", "BrakeLight", "TailChrome", "ReverseLens") and not mat.startswith("Headlight")
        xs = [abs(p[0][0]) for p in corners]
        if not movable or mat == "Seat":
            emit(rest, mat, corners)
        elif (MIRROR_Y[0] < center[1] < MIRROR_Y[1] and MIRROR_Z[0] < center[2] < MIRROR_Z[1]
              and (abs(center[0]) > MIRROR_FAR_X
                   or (mat in ("Mirror", "BlackPlastic") and abs(center[0]) > MIRROR_X))):
            emit("door_f" + door_side, mat, corners)        # mirror: whole, with the door
        elif mat == "Interior" and (center[2] > BELT_Z
                                     or B_PILLAR_Y[0] < center[1] < B_PILLAR_Y[1]):
            emit(rest, mat, corners)                          # pillars, roof edge: body
        elif max(xs) > door_depth(mat, center[1]) and any(
                inside(FRONT_DOOR, p[0][1], p[0][2]) or inside(REAR_DOOR, p[0][1], p[0][2])
                for p in corners):
            # Cut exactly at the door's depth: big interior triangles reach from the door far
            # into the cabin, so only the part outboard of the line goes with the door.
            limit = door_depth(mat, center[1])
            sx = 1 if door_side == "l" else -1
            line = ((sx * limit, -100.0), (sx * limit, 100.0))   # x = ±limit, in the (x, y) view
            polys = {"door_f" + door_side: FRONT_DOOR, "door_r" + door_side: REAR_DOOR}
            for piece in split(corners, line[0], line[1], (0, 1)):
                pc_x = sum(abs(p[0][0]) for p in piece) / len(piece)
                tris = [[piece[0], piece[i], piece[i + 1]] for i in range(1, len(piece) - 1)]
                for tri in tris:
                    if pc_x > limit:
                        for which, t in slice_by(tri, polys, (1, 2)):
                            emit(which or rest, mat, t)
                    else:
                        emit(rest, mat, tri)
        elif min(p[0][1] for p in corners) > LIFTGATE_INNER_Y and any(
                inside(LIFTGATE, p[0][0], p[0][2]) for p in corners):
            for which, tri in slice_by(corners, {"liftgate": LIFTGATE}, (0, 2)):
                emit(which or rest, mat, tri)
        elif min(p[0][2] for p in corners) > HOOD_INNER_Z and max(p[0][2] for p in corners) \
                < TOP_Z["hood"][1] and any(inside(HOOD, p[0][0], p[0][1]) for p in corners):
            for which, tri in slice_by(corners, {"hood": HOOD}, (0, 1)):
                emit(which or rest, mat, tri)
        elif abs(nx) == big and abs(center[0]) > SIDE_X and mat in PART_MATS:
            polys = {"door_f" + door_side: FRONT_DOOR, "door_r" + door_side: REAR_DOOR,
                     "liftgate": LIFTGATE_SIDE, "hood": HOOD_SIDE}
            for which, tri in slice_by(corners, polys, (1, 2)):
                emit(which or rest, mat, tri)
        elif ny == big and center[1] > LIFTGATE_FROM_Y:
            # rear-facing, at the back: everything on the liftgate goes with it (glass, badges, plate)
            for which, tri in slice_by(corners, {"liftgate": LIFTGATE}, (0, 2)):
                emit(which or rest, mat, tri)
        elif -ny == big and mat in PART_MATS and center[1] < HOOD_LIP_Y:
            for which, tri in slice_by(corners, {"hood": HOOD_SIDE}, (1, 2)):
                emit(which or rest, mat, tri)
        elif nz == big and mat in PART_MATS:
            z = center[2]
            polys = {}
            if TOP_Z["hood"][0] < z < TOP_Z["hood"][1]:
                polys["hood"] = HOOD
            if TOP_Z["liftgate"][0] < z < TOP_Z["liftgate"][1]:
                polys["liftgate"] = LIFTGATE_TOP
            if TOP_Z["door"][0] < z < TOP_Z["door"][1]:
                polys.update(DOOR_TOPS)
            for which, tri in slice_by(corners, polys, (0, 1)) if polys else [(None, corners)]:
                emit(which or rest, mat, tri)
        else:
            emit(rest, mat, corners)

    # Pivots (scene cm): doors hinge on their front edge, the liftgate on its top edge, the hood
    # on its rear edge; tires spin about their own center.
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
            # The hinge is on the door's own skin at its front edge: measured on the painted
            # skin only, so the mirror (which sticks out further) doesn't move it off the car.
            skin = [p for (pt, mat), vs in groups.items() if pt == part and mat == "Body"
                    for p, _ in vs] or parts[part]
            front = min(p[2] for p in skin)
            near = [p for p in skin if p[2] < front + 15.0] or skin
            side_x = (min(p[0] for p in near) if part.endswith("l")
                      else max(p[0] for p in near))
            pivots[part] = (side_x, mid[1], front)
        elif part == "liftgate":
            # the hinge: the top edge, where the liftgate meets the roof
            top = [p for p in parts[part] if p[1] > mx[1] - 4.0]
            pivots[part] = (0.0, mx[1], min(p[2] for p in top))
        elif part == "hood":
            pivots[part] = (0.0, mx[1], mx[2])                  # rear edge (towards +Z)
        else:
            pivots[part] = tuple(mid)

    with open(dst, "wb") as out:
        out.write(b"ESCPART1")
        out.write(struct.pack("<I", len(groups)))
        for (part, mat), vs in sorted(groups.items()):
            if mat in PALETTE:
                r, g, b, alpha = rgba(PALETTE[mat] or PAINT)
            else:
                r, g, b = colors.get(mat, (0.6, 0.6, 0.6))
                alpha = 1.0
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
    args = sys.argv[1:]
    if "--paint" in args:
        i = args.index("--paint")
        PAINT = args[i + 1]
        del args[i:i + 2]
    if len(args) not in (2, 3):
        sys.exit(__doc__)
    main(args[0], args[1], args[2] if len(args) == 3 else None)
