"""Fewer triangles for a writer.Character, with no library: weld() shares equal vertices, reduce() collapses
edges, cheapest first by quadric error (Garland and Heckbert).

A collapse moves a vertex onto its neighbour and never makes a new one, so every vertex left keeps its own
texture coordinates, normal and bone weights. Vertices at one place with different texture coordinates (a seam)
are one point here with several wedges: a collapse is done only when the removed triangles say which wedge each
one becomes, so seams stay closed. An open edge (hair cards, cuffs) collapses only along itself.
"""
import heapq
import math


def weld(ch, new):
    """CH with equal vertices shared. NEW makes an empty character."""
    out, ids, remap = new(), {}, []
    for p, n, uv, inf in zip(ch.positions, ch.normals, ch.uvs, ch.influences):
        key = (tuple(round(c, 6) for c in p), tuple(round(c, 2) for c in n), tuple(round(c, 5) for c in uv),
               tuple((b, round(w, 3)) for b, w in inf))
        if key not in ids:
            ids[key] = len(ids)
            out.positions.append(p)
            out.normals.append(n)
            out.uvs.append(uv)
            out.influences.append(inf)
        remap.append(ids[key])
    for t in ch.triangles:
        a, b, c = (remap[v] for v in t)
        if a != b and b != c and a != c:
            out.triangles.append((a, b, c))
    return out


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _plane(n, p, w):
    a, b, c = n
    d = -_dot(n, p)
    return (w * a * a, w * a * b, w * a * c, w * a * d, w * b * b, w * b * c, w * b * d, w * c * c, w * c * d, w * d * d)


def _error(q, p):
    x, y, z = p
    return (q[0] * x * x + 2 * q[1] * x * y + 2 * q[2] * x * z + 2 * q[3] * x + q[4] * y * y + 2 * q[5] * y * z
            + 2 * q[6] * y + q[7] * z * z + 2 * q[8] * z + q[9])


def reduce(ch, target, new, weight=None):
    """CH with at most about TARGET triangles. WEIGHT(position) > 1 keeps more detail there."""
    if len(ch.triangles) <= target:
        return ch
    ids, pt, P = {}, [], []
    for p in ch.positions:
        k = tuple(round(c, 6) for c in p)
        if k not in ids:
            ids[k] = len(P)
            P.append(p)
        pt.append(ids[k])
    T, seen = [], set()
    for t in ch.triangles:
        q = tuple(pt[v] for v in t)
        if len(set(q)) == 3:
            T.append(list(t))
    tris_of = [set() for _ in P]
    for i, t in enumerate(T):
        for v in t:
            tris_of[pt[v]].add(i)
    Q = [[0.0] * 10 for _ in P]

    def add(v, q):
        s = Q[v]
        for k in range(10):
            s[k] += q[k]
    edges = {}
    for i, t in enumerate(T):
        a, b, c = (pt[v] for v in t)
        n = _cross(_sub(P[b], P[a]), _sub(P[c], P[a]))
        ln = math.sqrt(_dot(n, n))
        if ln > 1e-14:
            q = _plane((n[0] / ln, n[1] / ln, n[2] / ln), P[a], ln / 2)
            for v in (a, b, c):
                add(v, q)
        for u, v in ((a, b), (b, c), (c, a)):
            edges.setdefault((min(u, v), max(u, v)), []).append(i)
    # an open edge: a plane standing on it, so that moving off the edge costs
    for (u, v), ts in edges.items():
        if len(ts) == 1:
            a, b, c = (P[pt[x]] for x in T[ts[0]])
            n = _cross(_sub(b, a), _sub(c, a))
            e = _sub(P[v], P[u])
            m = _cross(e, n)
            ln = math.sqrt(_dot(m, m))
            if ln > 1e-14:
                q = _plane((m[0] / ln, m[1] / ln, m[2] / ln), P[u], _dot(e, e) * 2)
                add(u, q)
                add(v, q)
    W = [weight(p) if weight else 1.0 for p in P]
    stamp = [0] * len(P)
    alive = [True] * len(T)
    heap = []

    def push(u, v):
        for a, b in ((u, v), (v, u)):
            q = [x + y for x, y in zip(Q[a], Q[b])]
            d = _sub(P[a], P[b])
            # the small length term settles flat areas, where every collapse costs nothing
            cost = (max(0.0, _error(q, P[b])) + 1e-9 * _dot(d, d)) * max(W[a], W[b])
            heapq.heappush(heap, (cost, a, b, stamp[a], stamp[b]))
    for u, v in edges:
        push(u, v)
    left = len(T)

    def ring(v):
        out = {}
        for i in tris_of[v]:
            for x in T[i]:
                if pt[x] != v:
                    out[pt[x]] = out.get(pt[x], 0) + 1
        return out
    while left > target and heap:
        cost, a, b, sa, sb = heapq.heappop(heap)
        if sa != stamp[a] or sb != stamp[b] or not tris_of[a] or not tris_of[b]:
            continue
        ra = ring(a)
        if b not in ra:
            continue
        gone = tris_of[a] & tris_of[b]
        if any(c == 1 for c in ra.values()) and ra[b] != 1:
            continue                                   # an open edge's vertex moves along that edge only
        rb = ring(b)
        if len(set(ra) & set(rb)) != len(gone):
            continue                                   # it would pinch the surface
        wedge, ok = {}, True
        for i in gone:
            va = next(x for x in T[i] if pt[x] == a)
            vb = next(x for x in T[i] if pt[x] == b)
            if wedge.setdefault(va, vb) != vb:
                ok = False
        stay = tris_of[a] - gone
        for i in stay:
            if not ok:
                break
            k = next(j for j, x in enumerate(T[i]) if pt[x] == a)
            if T[i][k] not in wedge:
                ok = False
                break
            u, v = P[pt[T[i][(k + 1) % 3]]], P[pt[T[i][(k + 2) % 3]]]
            n0 = _cross(_sub(u, P[a]), _sub(v, P[a]))
            n1 = _cross(_sub(u, P[b]), _sub(v, P[b]))
            if _dot(n0, n1) <= 0.2 * math.sqrt(_dot(n0, n0) * _dot(n1, n1)):
                ok = False                             # it would turn a triangle over
        if not ok:
            continue
        for i in gone:
            alive[i] = False
            for x in T[i]:
                tris_of[pt[x]].discard(i)
        left -= len(gone)
        for i in stay:
            T[i] = [wedge[x] if pt[x] == a else x for x in T[i]]
            tris_of[b].add(i)
        tris_of[a] = set()
        add(b, Q[a])
        stamp[a] += 1
        stamp[b] += 1
        for v in ring(b):
            push(b, v)
    out, remap = new(), {}
    for i, t in enumerate(T):
        if not alive[i]:
            continue
        for v in t:
            if v not in remap:
                remap[v] = len(out.positions)
                out.positions.append(ch.positions[v])
                out.normals.append(ch.normals[v])
                out.uvs.append(ch.uvs[v])
                out.influences.append(ch.influences[v])
        out.triangles.append(tuple(remap[v] for v in t))
    return out


def join(parts, new):
    out = new()
    for ch in parts:
        base = len(out.positions)
        out.positions += ch.positions
        out.normals += ch.normals
        out.uvs += ch.uvs
        out.influences += ch.influences
        out.triangles += [tuple(base + v for v in t) for t in ch.triangles]
    return out


HAIR_SHARE = 0.2   # of the triangles: hair is thousands of loose cards and would take most of them
FACE_WEIGHT = 25   # errors are squared distances, so 25 keeps the face about five times closer


def fit(body, hair, target, new, head):
    """BODY and HAIR (either may be empty) as one character of about TARGET triangles. HEAD: the head bone's
    place; the front of the head keeps more detail."""
    def face(p):
        return FACE_WEIGHT if p[1] < head[1] and abs(p[0] - head[0]) < 0.1 and -0.06 < p[2] - head[2] < 0.2 else 1.0
    if len(body.triangles) + len(hair.triangles) <= target:
        return join((body, hair), new)
    top = min(len(hair.triangles), round(target * HAIR_SHARE))
    small = reduce(hair, top, new)
    return join((reduce(body, target - len(small.triangles), new, face), small), new)
