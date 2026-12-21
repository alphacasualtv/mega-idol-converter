"""Read and re-encode GTA VI model resources (.zdd / .zdr), the first part of the VicePeds model writer.

A decoded resource (what `vicerpf cat` writes) is its virtual block, then its physical block; pointers are
0x50000000 + virtual offset or 0x60000000 + physical offset. Layouts are from vicerpf's docs/FORMAT.md, "Models".

    python -I zdd.py info <file.zdd> <virtual size>        what the resource holds
    python -I zdd.py roundtrip <file.zdd> <virtual size>   decode every stream and meshlet buffer, encode it
                                                           again and compare with the original bytes

The round trip is the writer's test: what this file encodes must come out byte for byte as the game's own.
"""
import struct
import sys

VBASE, PBASE = 0x5000_0000, 0x6000_0000
SLOT_NAMES = {0: "position", 4: "normal", 8: "tangent", 9: "tangent", 10: "tangent", 11: "tangent", 16: "weights0",
              17: "weights1", 20: "bones0", 21: "bones1", 24: "colour0", 25: "colour1", 26: "colour2",
              28: "uv0", 29: "uv1", 30: "uv2", 31: "uv3", 33: "slot33"}


class Res:
    def __init__(self, data, virt):
        self.d = bytearray(data)
        self.virt = virt

    def u8(self, o): return self.d[o]
    def u16(self, o): return struct.unpack_from("<H", self.d, o)[0]
    def u32(self, o): return struct.unpack_from("<I", self.d, o)[0]
    def u64(self, o): return struct.unpack_from("<Q", self.d, o)[0]
    def f32(self, o): return struct.unpack_from("<f", self.d, o)[0]

    def v(self, o):
        """The virtual-block offset the pointer at o points to, or None."""
        p = self.u64(o)
        return p - VBASE if VBASE <= p < VBASE + self.virt else None

    def p(self, o):
        """The resource offset of the physical-block pointer at o, or None."""
        p = self.u64(o)
        return self.virt + p - PBASE if PBASE <= p < PBASE + len(self.d) - self.virt else None

    def geometry_like(self, g):
        try:
            vb = self.v(g + 8)
            ml = self.v(g + 0x40)
            return vb is not None and self.p(vb + 0x18) is not None and self.v(vb + 0x40) is not None \
                and ml is not None and self.v(ml) is not None and self.p(self.v(ml) + 0x18) is not None
        except struct.error:
            return False

    def models(self, l):
        a, n = self.v(l), self.u16(l + 8)
        if a is None or not 0 < n <= 64:
            return None
        ms = [self.v(a + 8 * i) for i in range(n)]
        if None in ms:
            return None
        for m in ms:
            ga, gn = self.v(m + 8), self.u16(m + 0x36)
            if ga is None or not 0 < gn <= 1024 or not all(self.v(ga + 8 * i) is not None and self.geometry_like(self.v(ga + 8 * i)) for i in range(gn)):
                return None
        return ms

    def drawables(self):
        """(drawable offset, [model offsets]) for every drawable, found by its shape as vicerpf does."""
        out = []
        for o in range(0, max(0, self.virt - 0x60), 16):
            try:
                l = self.v(o + 0x50)
                ms = self.models(l) if l is not None else None
            except struct.error:
                ms = None
            if ms:
                out.append((o, ms))
        return out


class Geometry:
    """One geometry's buffers: where they are and what they hold."""

    def __init__(self, r, g):
        self.r, self.g = r, g
        self.vb = r.v(g + 8)
        self.vd = r.p(self.vb + 0x18)
        self.decl = r.v(self.vb + 0x40)
        self.vlen = r.u32(self.vb + 8) * (r.u16(self.vb + 0xC) & 0xFFF)
        self.mo = r.v(g + 0x40)
        self.ml = r.v(self.mo)
        self.md = r.p(self.ml + 0x18)
        self.mlen = r.u32(self.ml + 8) * (r.u16(self.ml + 0xC) & 0xFFF)
        self.slots = []
        for s in range(52):
            size, fmt = r.u8(self.decl + 0xD0 + s), r.u8(self.decl + 0x104 + s)
            if size:
                self.slots.append((s, r.u32(self.decl + 4 * s), size, fmt))
        md = self.md
        self.nmeshlets, self.ntris, self.nrefs = r.u16(md), r.u32(md + 4), r.u32(md + 8)
        self.wide = 12 + 16 * self.nmeshlets + 4 * self.ntris + 2 * self.nrefs > max(self.mlen, 1) and self.mlen > 0
        self.nverts = self.vertex_count()

    def vertex_count(self):
        r = self.r
        refs = self.md + 12 + 16 * self.nmeshlets + 4 * self.ntris
        w = 4 if self.wide else 2
        return 1 + max((r.u32(refs + 4 * i) if self.wide else r.u16(refs + 2 * i)) for i in range(self.nrefs)) if self.nrefs else 0

    def header(self):
        return bytes(self.r.d[self.vd:self.vd + (self.slots[0][1] if self.slots else 0)])


# ---------- encoders: each takes decoded values and gives the stream's bytes ----------

def decode_positions(r, gm):
    s, off, size, fmt = next(x for x in gm.slots if x[0] == 0)
    at = gm.vd + off
    if (size, fmt) == (12, 6):
        return "float", [struct.unpack_from("<3f", r.d, at + 12 * i) for i in range(gm.nverts)], None
    assert (size, fmt) == (8, 0x10), (size, fmt)
    o = struct.unpack_from("<3f", r.d, gm.vd + 0x60)
    sc = struct.unpack_from("<3f", r.d, gm.vd + 0x70)
    order = r.u32(gm.vd + 0x6C)
    fields = []
    for i in range(gm.nverts):
        q = r.u64(at + 8 * i)
        fields.append(((q >> 8) & 0xFFFFFF, ((q >> 32) & 0xFFFF) << 8 | (q & 0xFF), q >> 48))
    return "packed", fields, (o, sc, order)


def pack_position_fields(a, b, c):
    """Inverse of the reader: A = bits 8-31, B = bits 32-47 above bits 0-7, C = bits 48-63."""
    return (b & 0xFF) | (a & 0xFFFFFF) << 8 | ((b >> 8) & 0xFFFF) << 32 | (c & 0xFFFF) << 48


def quantize_positions(points, order):
    """Fields, offsets and scales for float positions (x, y, z): the writer's own encoding, 24/24/16 bits."""
    # the axis each field holds, as the reader maps them: order 0: (A, B, C) = (z, y, x); 1: (z, x, y); 2: (x, y, z)
    axes = {0: (2, 1, 0), 1: (2, 0, 1), 2: (0, 1, 2)}[order]
    bits = (24, 24, 16)
    offs, scales, fields = [], [], []
    for k in range(3):
        vals = [p[axes[k]] for p in points]
        lo, hi = min(vals), max(vals)
        top = (1 << bits[k]) - 1
        sc = (hi - lo) / top if hi > lo else 1.0
        offs.append(lo)
        scales.append(sc)
    for p in points:
        fields.append(tuple(min((1 << bits[k]) - 1, max(0, round((p[axes[k]] - offs[k]) / scales[k]))) for k in range(3)))
    return fields, offs, scales


def roundtrip(path, virt):
    data = open(path, "rb").read()
    r = Res(data, virt)
    ds = r.drawables()
    ok = bad = 0
    report = []
    for di, (dr, ms) in enumerate(ds):
        for mi, m in enumerate(ms):
            ga, gn = r.v(m + 8), r.u16(m + 0x36)
            for gi in range(gn):
                gm = Geometry(r, r.v(ga + 8 * gi))
                tag = f"drawable {di} model {mi} geometry {gi}"
                # positions: decode to fields and re-pack (exact), and decode to floats and re-quantize (measured)
                kind, vals, extra = decode_positions(r, gm)
                s0 = next(x for x in gm.slots if x[0] == 0)
                at = gm.vd + s0[1]
                if kind == "packed":
                    out = b"".join(struct.pack("<Q", pack_position_fields(*f)) for f in vals)
                    same = out == bytes(r.d[at:at + 8 * gm.nverts])
                    o, sc, order = extra
                    axes = {0: (2, 1, 0), 1: (2, 0, 1), 2: (0, 1, 2)}[order]
                    pts = []
                    for f in vals:
                        v = [f[k] * sc[k] + o[k] for k in range(3)]
                        p = [0.0] * 3
                        for k in range(3):
                            p[axes[k]] = v[k]
                        pts.append(p)
                    fields2, offs2, scales2 = quantize_positions(pts, order)
                    err = max(abs(fields2[i][k] * scales2[k] + offs2[k] - (vals[i][k] * sc[k] + o[k])) for i in range(len(vals)) for k in range(3)) if vals else 0
                    report.append(f"{tag}: {gm.nverts} vertices, positions re-packed {'exactly' if same else 'DIFFERENTLY'}; re-quantized from floats within {err * 1000:.3f} mm")
                else:
                    out = b"".join(struct.pack("<3f", *p) for p in vals)
                    same = out == bytes(r.d[at:at + 12 * gm.nverts])
                    report.append(f"{tag}: {gm.nverts} float positions re-written {'exactly' if same else 'DIFFERENTLY'}")
                ok += same
                bad += not same
                # meshlets: decode to triangles of global indices, then re-build meshlets with the same split and compare
                same_m = check_meshlets(r, gm)
                report.append(f"{tag}: {gm.nmeshlets} meshlets, {gm.ntris} triangles, {gm.nrefs} references: re-encoded {'exactly' if same_m else 'DIFFERENTLY'}")
                ok += same_m
                bad += not same_m
    return ok, bad, report


def meshlet_records(r, gm):
    md = gm.md
    recs = []
    for k in range(gm.nmeshlets):
        recs.append(struct.unpack_from("<HHHHIHH", r.d, md + 12 + 16 * k))
    return recs


def check_meshlets(r, gm):
    """Decode the meshlet buffer into per-meshlet (references, local triangles) and encode it again."""
    md = gm.md
    recs = meshlet_records(r, gm)
    tris_at = md + 12 + 16 * gm.nmeshlets
    refs_at = tris_at + 4 * gm.ntris
    w = 4 if gm.wide else 2
    starts, last = [], (0, 0)
    for rec in recs:
        v, t = rec[2], rec[3]
        while v < last[0]: v += 1 << 16
        while t < last[1]: t += 1 << 16
        starts.append((v, t))
        last = (v, t)
    meshlets = []
    for k in range(gm.nmeshlets):
        v0, t0 = starts[k]
        v1, t1 = starts[k + 1] if k + 1 < gm.nmeshlets else (gm.nrefs, gm.ntris)
        refs = [r.u32(refs_at + 4 * i) if gm.wide else r.u16(refs_at + 2 * i) for i in range(v0, v1)]
        tris = [r.u32(tris_at + 4 * t) for t in range(t0, t1)]
        meshlets.append((refs, tris))
    out = bytearray(struct.pack("<HHII", gm.nmeshlets, r.u16(md + 2), gm.ntris, gm.nrefs))
    vpos = tpos = 0
    for k, (refs, tris) in enumerate(meshlets):
        rec = list(recs[k])
        rec[2], rec[3] = vpos & 0xFFFF, tpos & 0xFFFF
        out += struct.pack("<HHHHIHH", *rec)
        vpos += len(refs)
        tpos += len(tris)
    for refs, tris in meshlets:
        out += b"".join(struct.pack("<I", t) for t in tris)
    for refs, tris in meshlets:
        out += b"".join(struct.pack("<I" if gm.wide else "<H", x) for x in refs)
    return bytes(out) == bytes(r.d[md:md + len(out)])


def info(path, virt):
    data = open(path, "rb").read()
    r = Res(data, virt)
    print(f"{path}: {len(data)} bytes, virtual {virt}, physical {len(data) - virt}")
    for di, (dr, ms) in enumerate(r.drawables()):
        print(f"drawable {di} at 0x{dr:x}: {len(ms)} high-detail model(s), skeleton {'yes' if r.v(dr + 0x18) is not None else 'no'}")
        for mi, m in enumerate(ms):
            flags = r.u8(m + 0x31)
            nb = r.u16(m + 0x14)
            print(f"  model {mi} at 0x{m:x}: flags 0x{flags:02x}, {nb} bones named by hash")
            ga, gn = r.v(m + 8), r.u16(m + 0x36)
            for gi in range(gn):
                gm = Geometry(r, r.v(ga + 8 * gi))
                print(f"    geometry {gi}: {gm.nverts} vertices, {gm.ntris} triangles in {gm.nmeshlets} meshlets "
                      f"({gm.nrefs} refs, {'u32' if gm.wide else 'u16'}); vertex data {gm.vlen} bytes at phys 0x{gm.vd - virt:x}, "
                      f"meshlets {gm.mlen} bytes at phys 0x{gm.md - virt:x}")
                print("      header: " + gm.header()[:0x80].hex())
                print("      streams: " + ", ".join(f"{SLOT_NAMES.get(s, s)}@{off} {size}B fmt 0x{fmt:x}" for s, off, size, fmt in gm.slots))
                if gm.nmeshlets:
                    recs = meshlet_records(r, gm)
                    print("      first meshlets: " + "; ".join(str(x) for x in recs[:3]))


if __name__ == "__main__":
    cmd, path, virt = sys.argv[1], sys.argv[2], int(sys.argv[3], 0)
    if cmd == "info":
        info(path, virt)
    elif cmd == "roundtrip":
        ok, bad, rep = roundtrip(path, virt)
        print("\n".join(rep))
        print(f"{ok} parts exact, {bad} different")
        sys.exit(1 if bad else 0)
