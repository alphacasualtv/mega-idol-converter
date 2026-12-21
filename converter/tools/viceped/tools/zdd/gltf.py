"""A small glTF 2.0 binary (.glb) reader for the model writer: skinned triangle meshes, their skins and the
node tree. Pure Python, no dependencies. Only what the importer's exports and SixNG's exports use is read:
float, normalized and integer accessors, byte strides, indexed and non-indexed triangles."""
import json
import struct

_COMP = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
_NORM = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}


class Glb:
    def __init__(self, path):
        d = open(path, "rb").read()
        magic, version, length = struct.unpack_from("<III", d, 0)
        if magic != 0x46546C67:
            raise ValueError(f"{path} is not a glTF binary (.glb)")
        if version != 2:
            raise ValueError(f"{path} is glTF {version}, not 2")
        self.json, self.bin, off = None, b"", 12
        while off + 8 <= min(length, len(d)):
            clen, ctype = struct.unpack_from("<II", d, off)
            chunk = d[off + 8:off + 8 + clen]
            if ctype == 0x4E4F534A:
                self.json = json.loads(chunk)
            elif ctype == 0x004E4942:
                self.bin = chunk
            off += 8 + clen
        if self.json is None:
            raise ValueError(f"{path} has no JSON chunk")
        g = self.json
        self.nodes = g.get("nodes", [])
        self.parent = {}
        for i, n in enumerate(self.nodes):
            for c in n.get("children", []):
                self.parent[c] = i

    def accessor(self, i):
        """The accessor's elements as tuples; normalized integers become floats."""
        a = self.json["accessors"][i]
        fmt, size = _COMP[a["componentType"]]
        n = _NCOMP[a["type"]]
        count = a["count"]
        if "bufferView" not in a:
            return [(0,) * n] * count
        bv = self.json["bufferViews"][a["bufferView"]]
        if bv.get("buffer", 0) != 0:
            raise ValueError("only the GLB's own buffer is read")
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride") or n * size
        unpack = struct.Struct("<%d%s" % (n, fmt)).unpack_from
        out = [unpack(self.bin, start + stride * k) for k in range(count)]
        if a.get("normalized") and a["componentType"] in _NORM:
            s = _NORM[a["componentType"]]
            out = [tuple(max(-1.0, x / s) for x in v) for v in out]
        if "sparse" in a:
            raise ValueError("sparse accessors are not read")
        return out

    def node_name(self, i):
        return self.nodes[i].get("name", f"node{i}")

    def local_matrix(self, i):
        n = self.nodes[i]
        if "matrix" in n:
            return list(n["matrix"])
        return trs(n.get("translation", (0, 0, 0)), n.get("rotation", (0, 0, 0, 1)), n.get("scale", (1, 1, 1)))

    def world_matrix(self, i):
        m = self.local_matrix(i)
        p = self.parent.get(i)
        while p is not None:
            m = mat_mul(self.local_matrix(p), m)
            p = self.parent.get(p)
        return m

    def skinned_primitives(self):
        """(node index, primitive, skin) for every triangle primitive of a node that has a mesh."""
        for i, n in enumerate(self.nodes):
            if "mesh" not in n:
                continue
            mesh = self.json["meshes"][n["mesh"]]
            skin = self.json["skins"][n["skin"]] if "skin" in n else None
            for p in mesh["primitives"]:
                if p.get("mode", 4) != 4:
                    continue
                yield i, p, skin


# ---------- 4x4 column-major matrices (glTF's order) ----------

def trs(t, r, s):
    x, y, z, w = r
    xx, yy, zz, xy, xz, yz, wx, wy, wz = x * x, y * y, z * z, x * y, x * z, y * z, w * x, w * y, w * z
    return [
        (1 - 2 * (yy + zz)) * s[0], (2 * (xy + wz)) * s[0], (2 * (xz - wy)) * s[0], 0,
        (2 * (xy - wz)) * s[1], (1 - 2 * (xx + zz)) * s[1], (2 * (yz + wx)) * s[1], 0,
        (2 * (xz + wy)) * s[2], (2 * (yz - wx)) * s[2], (1 - 2 * (xx + yy)) * s[2], 0,
        t[0], t[1], t[2], 1,
    ]


def mat_mul(a, b):
    """a * b, both column-major."""
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def mat_point(m, p):
    x, y, z = p
    return (m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13], m[2] * x + m[6] * y + m[10] * z + m[14])


def mat_dir(m, v):
    x, y, z = v
    return (m[0] * x + m[4] * y + m[8] * z, m[1] * x + m[5] * y + m[9] * z, m[2] * x + m[6] * y + m[10] * z)
