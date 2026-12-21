"""Give the target the body a character looks like it has: what bullets, cars and walls hit.

The game has two bodies for a person, both made for Jason's 1.83 m:

  the hit shapes   28 capsules and boxes, each tied to one of 21 bones, in the skeleton's own file (.zft). They are what
                   bullets and cars touch, and the body that falls over. Here each is moved and sized to the part of the
                   mesh that its bone carries.
  the walking one  an upright capsule that walks into walls and people, a line of data.rpf/data/pedbounds.zmt that a
                   person's definition names (PedCapsuleName). Jason's is shared by 1,498 people, so he gets one of the
                   lines that nobody uses, with his own values at the character's size.

The root stays a metre above the ground (skeleton.py), so heights are scaled about the ground, 1 m below it.

How the hit shapes are stored (checked on the file itself, which these rules give back): the fragment's +0x28 has 0x50
bytes per shape: its turn and place in its bone's frame, inertia and mass, the shape, its group (the bone, +0x20) and its
number; the list at +0x10 has all of them with their places in the rest pose, the box around them, the centre and a tree.
"""
import math
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skeleton  # noqa: E402
import writer  # noqa: E402
from zdd import Res  # noqa: E402

BOUNDS_ENTRY = "data.rpf/data/pedbounds.zmt"
JASON = 1.83           # metres
CAPSULE = "0x0B57B5CA"  # Jason's walking capsule
SPARE = "0xF0542A15"    # one of the same kind that no one in metapeds.zmt names
CAPSULE_FIELD = "_0xD6ECDA08"
# the fields' names, found by hashing (joaat with capitals kept); the two without one go with Radius in every animal
RADII = {"_0xBB6AF9A2": "Radius", "_0xBCA427AD": "(radius)", "_0x111E1C4B": "RadiusWalking", "_0x2ED1DBAF": "RadiusRunning",
         "_0xA017B56C": "RadiusCrouched", "_0xD8258606": "RadiusProne", "_0xF40678C1": "RadiusInCover", "_0x81347F84": "(radius)",
         "_0xB2800F5E": "RadiusMobilePhone", "_0x0BEC3C21": "RadiusWeaponBlocked"}
HEIGHTS = {"_0xA4EF4B74": "HeadHeight", "_0x134DD4EE": "KneeHeight", "_0x8B5246E7": "HeadHeightCrouched", "_0x4C6A9A23": "HeadHeightProne"}
BOTTOM, MASS, PROBE, REACH = "_0x3EDD5E00", "_0x6BEBDAD6", "_0x802A31A0", "_0x18D5BFCD"  # CapsuleZOffset, Mass, ProbeRadius, GroundOffsetExtend


def clamp(x, low, high):
    return max(low, min(high, x))


def share(values, part):
    values = sorted(values)
    return values[clamp(int(part * (len(values) - 1) + 0.5), 0, len(values) - 1)]


def turn(m, p):
    """A direction in M's frame -> outside it."""
    return [sum(p[j] * m[4 * j + k] for j in range(3)) for k in range(3)]


def inside(m, p):
    """A point outside -> in M's frame (a turn and a move)."""
    d = [p[k] - m[12 + k] for k in range(3)]
    return [sum(d[k] * m[4 * j + k] for k in range(3)) for j in range(3)]


def solid(kind, size):
    """Inertia per kilogram and volume. SIZE: radius and half height (with its caps) for a capsule, half sides for a box."""
    if kind == 3:
        a, b, c = size
        return ((b * b + c * c) / 3, (a * a + c * c) / 3, (a * a + b * b) / 3), 8 * a * b * c
    r, half = size
    h = 2 * max(half - r, 0.0)
    tube, ball = math.pi * r * r * h, 4 / 3 * math.pi * r ** 3
    whole = tube + ball
    side = (tube * (r * r / 4 + h * h / 12) + ball * (0.4 * r * r + h * h / 4 + 0.375 * h * r)) / whole
    return (side, (tube * r * r / 2 + ball * 0.4 * r * r) / whole, side), whole


class Shapes:
    """The hit shapes of a fragment."""

    def __init__(self, data, virt):
        self.d, self.r = data, Res(data, virt)
        r = self.r
        self.phys = r.v(0x10)
        self.list = r.v(self.phys + 0x20)
        self.ptrs, self.places, self.tree = (r.v(self.list + o) for o in (0x70, 0x78, 0xA0))
        groups, recs = r.v(0x20), r.v(0x28)
        ng, n = struct.unpack_from("<HH", data, 0x34)
        if struct.unpack_from("<H", data, self.list + 0x98)[0] != n:
            raise SystemExit("the skeleton file's hit shapes aren't laid out as expected")
        _, b, _, _, names = skeleton.tables(data, virt)
        self.names, self.parent, self.world = names, [], []
        for i in range(len(names)):
            rec = b + 0x50 * i
            p = struct.unpack_from("<h", data, rec + 0x46)[0]
            m = skeleton._matrix(struct.unpack_from("<4f", data, rec), struct.unpack_from("<3f", data, rec + 16))
            self.parent.append(p)
            self.world.append(skeleton._times(m, self.world[p]) if p >= 0 else m)
        by_hash = {writer.joaat(x): i for i, x in enumerate(names)}
        self.groups = [by_hash[r.u32(groups + 0x70 * g + 8)] for g in range(ng)]  # bone of each group
        self.items = []
        for i in range(n):
            o = recs + 0x50 * i
            group, number = struct.unpack_from("<HH", data, o + 0x48)
            shape = r.v(self.ptrs + 8 * number)
            if shape != r.v(o + 0x30) or data[shape + 0x10] not in (1, 2, 3):
                raise SystemExit(f"hit shape {i} isn't laid out as expected")
            self.items.append({"rec": o, "group": group, "number": number, "at": shape, "kind": data[shape + 0x10],
                               "half": struct.unpack_from("<3f", data, shape + 0x20),
                               "local": skeleton._matrix(struct.unpack_from("<4f", data, o), struct.unpack_from("<3f", data, o + 16)),
                               "mass": struct.unpack_from("<f", data, o + 0x2C)[0]})

    def place(self, item):
        return skeleton._times(item["local"], self.world[self.groups[item["group"]]])

    def box(self, item, m=None):
        """The box around a shape in its bone's frame, or outside with M its place there."""
        m = m or item["local"]
        e = [sum(item["half"][j] * abs(m[4 * j + k]) for j in range(3)) for k in range(3)]
        return [m[12 + k] - e[k] for k in range(3)], [m[12 + k] + e[k] for k in range(3)]


def sizes(shapes, ch):
    """For each group, the box of the mesh that its bone carries, in the bone's frame (None: too little of it)."""
    index, bone_group = {n: i for i, n in enumerate(shapes.names)}, {b: g for g, b in enumerate(shapes.groups)}
    of = {}

    def group(name):
        if name not in of:
            i = index.get(name, 0)
            while i >= 0 and i not in bone_group:
                i = shapes.parent[i]
            of[name] = bone_group.get(i, 0)
        return of[name]
    points = [[] for _ in shapes.groups]
    for p, inf in zip(ch.positions, ch.influences):
        got = {}
        for b, w in inf:
            got[group(b)] = got.get(group(b), 0.0) + w
        g = max(got, key=got.get)
        if got[g] > 0.5:
            points[g].append(p)
    out = []
    for g, some in enumerate(points):
        if len(some) < 24:
            out.append(None)
            continue
        m = shapes.world[shapes.groups[g]]
        near = [inside(m, p) for p in some]
        out.append(([share([p[k] for p in near], 0.03) for k in range(3)], [share([p[k] for p in near], 0.97) for k in range(3)]))
    return out


def fit(data, virt, ch, height):
    """The fragment DATA (with the character's bones already in place) with hit shapes the size of the mesh CH."""
    s = Shapes(data, virt)
    out, scale = bytearray(data), height / JASON
    meshes = sizes(s, ch)
    for g, mesh in enumerate(meshes):
        mine = [x for x in s.items if x["group"] == g]
        boxes = [s.box(x) for x in mine]
        low, high = [min(b[0][k] for b in boxes) for k in range(3)], [max(b[1][k] for b in boxes) for k in range(3)]
        if mesh:
            by = [clamp((mesh[1][k] - mesh[0][k]) / (high[k] - low[k]), 0.4 * scale, 2.5 * scale) for k in range(3)]
            middle = [(mesh[0][k] + mesh[1][k]) / 2 for k in range(3)]
        else:
            by, middle = [scale] * 3, [(low[k] + high[k]) / 2 * scale for k in range(3)]
            if s.names[s.groups[g]] in skeleton.KEEP:  # this bone stays at Jason's height: go by the thighs instead
                thighs = [s.world[b][12:15] for b in s.groups if s.names[b] in ("SKEL_L_Thigh", "SKEL_R_Thigh")]
                middle = inside(s.world[s.groups[g]], [sum(t[k] for t in thighs) / len(thighs) for k in range(3)])
        for x in mine:
            m = x["local"]
            along = [math.sqrt(sum((m[4 * j + k] * by[k]) ** 2 for k in range(3))) for j in range(3)]
            m[12:15] = [middle[k] + (m[12 + k] - (low[k] + high[k]) / 2) * by[k] for k in range(3)]
            at, kind, half = x["at"], x["kind"], x["half"]
            old_unit, old_volume = solid(kind, half if kind == 3 else (half[0], half[1]))
            if kind == 3:
                new = [max(half[j] * along[j], 0.004) for j in range(3)]
                size, margin = new, struct.unpack_from("<f", data, at + 0x2C)[0] * min(new) / min(half)
                around = math.hypot(*new)
            else:
                wide = (along[0] + along[2]) / 2
                radius = max(half[0] * wide, 0.006)
                tall = max(half[1] * along[1], radius * 1.02)
                new, size, margin, around = [radius, tall, radius], (radius, tall), radius, tall
                if kind == 2:  # the thinner end
                    thin = struct.unpack_from("<f", data, at + 0x74)[0] * radius / half[0]
                    margin = thin
                    struct.pack_into("<3f", out, at + 0x70, radius, thin, 2 * (tall - radius))
            unit, volume = solid(kind, size)
            was = struct.unpack_from("<4f", data, at + 0x60)
            now = [was[k] * unit[k] / old_unit[k] for k in range(3)]
            x["half"], x["unit"], x["volume"], x["margin"] = new, now, was[3] * volume / old_volume, margin
            struct.pack_into("<f", out, at + 0x14, around)
            struct.pack_into("<4f", out, at + 0x20, *new, margin)
            struct.pack_into("<3f", out, at + 0x30, *(-c for c in new))
            struct.pack_into("<4f", out, at + 0x60, *now, x["volume"])
            struct.pack_into("<3f", out, x["rec"] + 0x10, *m[12:15])
            struct.pack_into("<3f", out, x["rec"] + 0x20, *(c * x["mass"] for c in now))
    _whole(s, data, out)
    return bytes(out)


def _centre(s, items):
    mass = sum(x["mass"] for x in items)
    mid = [sum(x["mass"] * s.place(x)[12 + k] for x in items) / mass for k in range(3)]
    unit = [0.0] * 3
    for x in items:
        m = s.place(x)
        d = [m[12 + k] - mid[k] for k in range(3)]
        for k in range(3):
            unit[k] += x["mass"] * (sum(m[4 * j + k] ** 2 * x["unit"][j] for j in range(3)) + sum(c * c for c in d) - d[k] * d[k]) / mass
    return mid, unit


def _whole(s, data, out):
    """The list's places, box, centre and tree, from the shapes as they are now."""
    def f(n, o, d=data):
        return struct.unpack_from(f"<{n}f", d, o)
    boxes = {}
    for x in s.items:
        m = s.place(x)
        boxes[x["number"]] = s.box(x, m)
        o = s.places + 64 * x["number"]
        for j in range(4):  # the fourth of each row isn't a number of the place
            struct.pack_into("<3f", out, o + 16 * j, *m[4 * j:4 * j + 3])
    low, high = [min(b[0][k] for b in boxes.values()) for k in range(3)], [max(b[1][k] for b in boxes.values()) for k in range(3)]
    middle = [(low[k] + high[k]) / 2 for k in range(3)]
    margin = min(x["margin"] for x in s.items)
    mid, unit = _centre(s, s.items)
    mass = sum(x["mass"] for x in s.items)
    struct.pack_into("<f", out, s.list + 0x14, math.dist(low, high) / 2)
    struct.pack_into("<4f", out, s.list + 0x20, *high, margin)
    struct.pack_into("<3f", out, s.list + 0x30, *low)
    struct.pack_into("<3f", out, s.list + 0x40, *middle)
    struct.pack_into("<3f", out, s.list + 0x50, *mid)
    struct.pack_into("<4f", out, s.list + 0x60, *unit, sum(x["volume"] for x in s.items))
    struct.pack_into("<3f", out, s.phys + 0x40, *(c * mass for c in unit))
    struct.pack_into("<3f", out, s.phys + 0x50, *(1 / (c * mass) for c in unit))
    t = s.tree
    step = [65534 / (high[k] - low[k]) for k in range(3)]
    struct.pack_into("<4f", out, t, *low, *f(1, t + 0x0C))
    struct.pack_into("<4f", out, t + 0x10, *high, margin)
    struct.pack_into("<4f", out, t + 0x20, *middle, margin / 2)
    struct.pack_into("<3f", out, t + 0x30, *step)
    struct.pack_into("<3f", out, t + 0x40, *(1 / c for c in step))
    nodes, count = s.r.v(t + 0x50), s.r.u32(t + 0x58)

    def node(i):
        """Fill node I and say where its branch ends and how large it is."""
        o = nodes + 16 * i
        what, leaf = struct.unpack_from("<HH", data, o + 12)
        if leaf:
            got, end = boxes[what], i + 1
        else:
            end, parts, j = i + what, [], i + 1
            while j < end:
                part, j = node(j)
                parts.append(part)
            got = [min(p[0][k] for p in parts) for k in range(3)], [max(p[1][k] for p in parts) for k in range(3)]
        lo = [clamp(math.floor((got[0][k] - middle[k]) * step[k]), -32768, 32767) for k in range(3)]
        hi = [clamp(math.ceil((got[1][k] - middle[k]) * step[k]), -32768, 32767) for k in range(3)]
        struct.pack_into("<6h", out, o, *lo, *hi)
        return got, end
    if node(0)[1] != count:
        raise SystemExit("the hit shapes' tree isn't laid out as expected")


def check(data, virt, ch):
    """Read the shapes back: is each where its bone says, inside the box and the tree, and how much of the mesh is near one?"""
    s = Shapes(data, virt)
    worst = 0.0
    low, high = struct.unpack_from("<3f", data, s.list + 0x30), struct.unpack_from("<3f", data, s.list + 0x20)
    for x in s.items:
        m, f = s.place(x), struct.unpack_from("<16f", data, s.places + 64 * x["number"])
        worst = max(worst, *(abs(m[k] - f[k]) for k in (0, 1, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14)))
        b = s.box(x, m)
        worst = max(worst, *(low[k] - b[0][k] for k in range(3)), *(b[1][k] - high[k] for k in range(3)))
        x["world"] = m
    z = [p[2] for p in ch.positions]
    spare = 0.15 * (max(z) - min(z)) + 0.05
    if low[2] < min(z) - spare or high[2] > max(z) + spare:
        raise SystemExit(f"the hit shapes reach from {low[2]:.2f} to {high[2]:.2f} m, and the character from {min(z):.2f} to {max(z):.2f} m")
    if not all(math.isfinite(v) for v in (*low, *high)) or worst > 1e-3 * max(1.0, high[2] - low[2]):
        raise SystemExit(f"the hit shapes came out {worst:.4f} m off")
    near = some = 0
    slack = 0.06 * (high[2] - low[2]) / 2
    for p in ch.positions[::max(1, len(ch.positions) // 1500)]:
        some += 1
        for x in s.items:
            q = inside(x["world"], p)
            if all(abs(q[k]) < x["half"][k] + slack for k in range(3)):
                near += 1
                break
    return near / some, [high[k] - low[k] for k in range(3)]


def measure(ch, virt, data):
    """The character's height, and how wide its trunk is against the hit shapes of Jason's."""
    z = [p[2] for p in ch.positions]
    height = max(z) - min(z)
    s = Shapes(data, virt)
    trunk = {g for g, b in enumerate(s.groups) if s.names[b] in ("SKEL_Pelvis", "SKEL_Spine0", "SKEL_Spine1", "SKEL_Spine2", "SKEL_Spine4")}
    meshes, wide = sizes(s, ch), []
    for g in trunk:
        if meshes[g]:
            m = s.world[s.groups[g]]
            corners = [turn(m, [meshes[g][i >> k & 1][k] for k in range(3)]) for i in range(8)]
            wide.append([(max(c[k] for c in corners) - min(c[k] for c in corners)) / 2 for k in range(2)])
    half = max((w[0] for w in wide), default=0.2 * height / JASON), max((w[1] for w in wide), default=0.14 * height / JASON)
    return height, half


def capsule(height, half):
    """Jason's walking capsule at this size: how much wider and taller, and how heavy."""
    scale = height / JASON
    # his chest is about 0.2 m to each side and 0.14 m deep, and his capsule 0.25 m
    wide = clamp((half[0] / 0.2 + half[1] / 0.14) / 2, 0.6 * scale, 1.4 * scale)
    return scale, wide, clamp(97 * scale ** 3, 5.0, 2000.0)


def bounds(xml, height, half):
    """pedbounds.zmt's XML with the spare line holding Jason's capsule at the character's size."""
    parts = re.split(r"(?=    <Item type=)", xml)
    def line(name):
        at = [i for i, p in enumerate(parts) if f"<_0xACEC22BE>{name}</_0xACEC22BE>" in p]
        if len(at) != 1:
            raise SystemExit(f"the list of bodies holds {name} {len(at)} times")
        return at[0]
    jason, spare = line(CAPSULE), line(SPARE)
    field = re.compile(r"^(      <(_0x[0-9A-F]{8})>)([^<]*)(</_0x[0-9A-F]{8}>)$", re.M)
    have, want = dict((m[2], m[3]) for m in field.finditer(parts[jason])), [m[2] for m in field.finditer(parts[spare])]
    if list(have) != want or re.search(r"type=\"(\w+)\"", parts[jason])[1] != re.search(r"type=\"(\w+)\"", parts[spare])[1]:
        raise SystemExit("the two bodies don't have the same fields")
    scale, wide, mass = capsule(height, half)

    def lifted(v):  # about the ground
        return (v + 1) * scale - 1
    new = dict(have, **{"_0xACEC22BE": SPARE})
    for k in RADII:
        new[k] = max(float(have[k]) * wide, 0.04)
    for k in HEIGHTS:
        new[k] = lifted(float(have[k]))
    # under the capsule there is room for a step; a wide one needs more of it on a slope
    new[BOTTOM] = -1 + clamp(0.25 * scale, 0.01, 0.6)
    new["_0xA4EF4B74"] = max(new["_0xA4EF4B74"], new[BOTTOM] + 2 * new["_0xBB6AF9A2"] + 0.02)
    new[MASS] = mass
    new[PROBE] = float(have[PROBE]) * clamp(wide, 0.3, 3.0)
    new[REACH] = float(have[REACH]) * clamp(scale, 0.3, 2.0)
    parts[spare] = field.sub(lambda m: m[1] + (new[m[2]] if isinstance(new[m[2]], str) else f"{new[m[2]]:.6g}") + m[4], parts[spare])
    return "".join(parts)


def redefine(xml):
    """metapeds.zmt's XML (from skeleton.redefine) with the target on the spare capsule."""
    if f"<{CAPSULE_FIELD}>{SPARE}<" in xml:
        raise SystemExit("someone uses the spare body")
    lines, mine, done = xml.split("\n"), False, 0
    for i, line in enumerate(lines):
        if "<_0xACEC22BE>" in line:
            mine = f"<_0xACEC22BE>{skeleton.TARGET}<" in line
        elif mine and f"<{CAPSULE_FIELD}>{CAPSULE}<" in line:
            lines[i] = line.replace(CAPSULE, SPARE)
            done += 1
    if done != 1:
        raise SystemExit(f"the target's body is named {done} times")
    return "\n".join(lines)
