"""Step 1 for the Pippa models (Blender 5.3): a .vrm made ready for step 2 (fit) and step 3 (textures).
   blender -b --factory-startup --python pippa_1_export.py -- <model.vrm> <out folder> [most triangles] [faces to cut up]
Writes source.glb (no images), one .png per material, textures.json (material -> image) and height.txt into the folder.
The .vrm is only read.

 - The game draws every face solid. Faces the texture shows only part of are cut up, and the pieces it does not show left out.
 - Her long hair has bones of its own, which the game would leave stiff: it follows the head, lower down partly the chest.
 - Cloth and hair of one layer get a back, 2 mm inside, where one can be seen: the game may draw front faces only.
 - The builder gives a texture 1024 pixels at most. The 4096 sheet is cut in windows (face, bands), each a texture.
 - Her size: the top of the head, without ears, as high as Pekora's (1.71 m), which the game's moves are known to suit."""
import json, math, os, shutil, sys, tempfile
import bpy, bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

src, out, *most = sys.argv[sys.argv.index("--") + 1:]
CROWN, OWN_CROWN = 1.71, 1.532  # Pekora's; hers (the same head in all four)
MOST = int(most[0]) if most else 49500  # triangles: build.py keeps 50,000, and 32,766 points
CUT = int(most[1]) if len(most) > 1 else 10 ** 6  # the faces cut up, at most: each makes about 20 more
HAIR = ("HairBack", "HairFront", "HairSide", "Braid")
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
with tempfile.TemporaryDirectory() as tmp:
    glb = shutil.copy(src, os.path.join(tmp, "model.glb"))
    bpy.ops.import_scene.gltf(filepath=glb)
    for im in bpy.data.images:
        if im.size[0]:
            im.pixels[0]  # read while the file is there
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
for o in [o for o in bpy.data.objects if o.type == "MESH" and not any(m.type == "ARMATURE" for m in o.modifiers)]:
    bpy.data.objects.remove(o)  # the importer's bone shapes
for pb in rig.pose.bones:
    pb.custom_shape = None
    pb.matrix_basis.identity()
(body,) = [o for o in bpy.data.objects if o.type == "MESH"]
if body.data.shape_keys:
    body.shape_key_clear()
me, world = body.data, body.matrix_world.copy()
z = [(world @ v.co).z for v in me.vertices]
height = (max(z) - min(z)) * CROWN / OWN_CROWN

# hair: head and chest share it
names = {g.index: g.name for g in body.vertex_groups}
moved = 0
for v in me.vertices:
    hair = [(g.group, g.weight) for g in v.groups if names[g.group].startswith(HAIR) and g.weight > 0]
    if not hair:
        continue
    w, chest = sum(x for _, x in hair), 0.5 * max(0.0, min(1.0, (1.22 - (world @ v.co).z) / 0.28))
    for i, _ in hair:
        body.vertex_groups[i].remove([v.index])
    body.vertex_groups["Head"].add([v.index], w * (1 - chest), "ADD")
    if chest:
        body.vertex_groups["UpperChest"].add([v.index], w * chest, "ADD")
    moved += 1
print("hair points shared out:", moved)

# feet: the slippers' inner ears touch, and some of their points hang on the other foot. Each loose part goes with its own leg.
near, spots = {}, {}
low = [v.index for v in me.vertices if (world @ v.co).z < .35]
for i in low:  # points in one place are one point
    spots.setdefault(tuple(round(x, 5) for x in me.vertices[i].co), []).append(i)
for group in spots.values():
    for i in group:
        near[i] = set(group)
for e in me.edges:
    a, b = e.vertices
    if a in near and b in near:
        near[a].add(b)
        near[b].add(a)
fixed, done = 0, set()
for i in low:
    if i in done:
        continue
    part, todo = [], [i]
    done.add(i)
    while todo:
        k = todo.pop()
        part.append(k)
        todo += [n for n in near[k] if n not in done]
        done |= near[k]
    own, other = (".L", ".R") if sum((world @ me.vertices[k].co).x for k in part) > 0 else (".R", ".L")
    for k in part:
        for g, w in [(g.group, g.weight) for g in me.vertices[k].groups if names[g.group].endswith(other) and g.weight > 0]:
            body.vertex_groups[g].remove([k])
            body.vertex_groups[names[g][:-2] + own].add([k], w, "ADD")
            fixed += 1
print("foot weights put on their own leg:", fixed)

images = []
for m in me.materials:
    im = next(n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE")
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    images.append((m.name, px.reshape(h, w, 4), m))

bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.triangulate(bm, faces=bm.faces)
uvl, deform = bm.loops.layers.uv.active, bm.verts.layers.deform.active
SPOTS = [((a + 1 / 3) / 6, (b + 1 / 3) / 6, (6 - a - b - 2 / 3) / 6) for a in range(6) for b in range(6 - a)]


def filled(px):
    """The image with its see-through pixels in the colour of the solid ones round them (the sheets have black or white there)."""
    solid = (px[..., 3:] >= .5).astype(np.float32)
    levels = [(px[..., :3] * solid, solid)]
    while min(levels[-1][1].shape[:2]) > 1:
        levels.append(tuple(x.reshape(x.shape[0] // 2, 2, x.shape[1] // 2, 2, -1).sum((1, 3)) for x in levels[-1]))
    colour = levels[-1][0] / np.maximum(levels[-1][1], 1e-6)
    for c, w in levels[-2::-1]:
        colour = np.where(w > 0, c / np.maximum(w, 1e-6), colour.repeat(2, 0).repeat(2, 1))
    px[..., :3] = np.where(solid > 0, px[..., :3], colour)


def solid(f):
    """The share of the face that the texture shows."""
    px = images[f.material_index][1]
    h, w = px.shape[:2]
    uv = [l[uvl].uv for l in f.loops]
    return sum(px[int(sum(b * c.y for b, c in zip(s, uv)) % 1 * h) % h, int(sum(b * c.x for b, c in zip(s, uv)) % 1 * w) % w, 3] >= .5 for s in SPOTS) / len(SPOTS)


# A face the texture shows only part of (a badge's outline, a lock's tip) is cut in 16, and the pieces that show are kept.
# Those where most would be drawn wrong come first; a face that is not cut up is kept when half of it shows.
part = sorted(((f.calc_area() * min(s, 1 - s), f.index, f) for f in bm.faces if .02 < (s := solid(f)) < .9), reverse=True)
part, whole = [f for _, _, f in part[:CUT]], {f for _, _, f in part[CUT:] if solid(f) >= .5}
bmesh.ops.subdivide_edges(bm, edges=list({e for f in part for e in f.edges}), cuts=3, use_grid_fill=True)
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
gone = [f for f in bm.faces if f not in whole and solid(f) < .34]
bmesh.ops.delete(bm, geom=gone, context="FACES")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
print("faces the texture shows part of, cut up:", len(part), "kept whole:", len(whole), "| faces it does not show, left out:", len(gone), "| triangles now:", len(bm.faces))
for _, px, _ in images:
    if px[..., 3].min() < .5:
        filled(px)  # what is left of a hole at a kept face's edge

# backs: a face whose back a straight line from outside can reach
bm.faces.ensure_lookup_table()
bm.normal_update()
tree = BVHTree.FromBMesh(bm)
N = 48
ball = []
for i in range(N):
    y = 1 - 2 * (i + .5) / N
    a = i * math.pi * (3 - math.sqrt(5))
    ball.append(Vector((math.cos(a) * math.sqrt(1 - y * y), y, math.sin(a) * math.sqrt(1 - y * y))))
bare = []
for f in bm.faces:
    n = f.normal
    if n.length < .5:
        continue
    at = f.calc_center_median() - n * 4e-4
    free = sum(tree.ray_cast(at, d)[0] is None for d in ball if d.dot(n) < -.15)
    if free >= 2:
        bare.append((free * math.sqrt(f.calc_area()), f))
bare.sort(key=lambda x: -x[0])
room = max(0, MOST - len(bm.faces))
picked = [f for _, f in bare[:room]]
print("faces with a back that shows:", len(bare), "given one:", len(picked))
twin = {}
for f in picked:
    for v in f.verts:
        if v not in twin:
            t = bm.verts.new(v.co - v.normal * .002)
            for k, x in v[deform].items():
                t[deform][k] = x
            twin[v] = t
for f in picked:
    loops = list(f.loops)[::-1]
    b = bm.faces.new([twin[l.vert] for l in loops])
    b.material_index, b.smooth = f.material_index, f.smooth
    for l, o in zip(b.loops, loops):
        l[uvl].uv = o[uvl].uv

# windows on the sheets: (left, bottom, right, top)
bm.faces.ensure_lookup_table()
bm.faces.index_update()  # home is by index, and the backs are new faces
parts = []  # (name, material, window)
bands = 3 if len(images) == 1 else 2
FACE = (0.0, 0.0, 0.74, 0.37)
for mi, (name, px, _) in enumerate(images):
    if mi:
        parts.append((name + "_outfit", mi, None))
        continue
    parts.append((name + "_face", mi, FACE))
    low, step = .28, (1 - .28) / bands  # overlapping, so that every face fits in one whole
    parts += [(f"{name}_{k + 1}", mi, (0.0, max(0.0, low + k * step - .04), 1.0, min(1.0, low + (k + 1) * step + .04))) for k in range(bands)]
home, late = {}, []
for f in bm.faces:
    uv = [l[uvl].uv.copy() for l in f.loops]
    for p, (_, mi, win) in enumerate(parts):
        if mi == f.material_index and (win is None or all(win[0] <= c.x <= win[2] and win[1] <= c.y <= win[3] for c in uv)):
            home[f.index] = p
            break
    else:
        late.append(f)
if late:  # below the bands and right of the face: the lowest band reaches down to them
    p = 1
    name, mi, win = parts[p]
    lowest = min(l[uvl].uv.y for f in late for l in f.loops)
    highest = max(max(l[uvl].uv.y for l in f.loops) for f in late)
    print("faces outside every window:", len(late), "reach", round(lowest, 3), round(highest, 3))
    parts[p] = (name, mi, (0.0, max(0.0, lowest - .002), 1.0, max(win[3], highest + .002)))
    for f in late:
        home[f.index] = p
table, mats = {}, []
for name, mi, win in parts:
    px = images[mi][1]
    h, w = px.shape[:2]
    l, b, r, t = win or (0, 0, 1, 1)
    x0, y0, x1, y1 = int(l * w), int(b * h), int(math.ceil(r * w)), int(math.ceil(t * h))
    crop = px[y0:y1, x0:x1].copy()
    crop[..., 3] = 1
    im = bpy.data.images.new(name, x1 - x0, y1 - y0, alpha=False)
    im.pixels.foreach_set(crop.ravel())
    im.filepath_raw, im.file_format = os.path.join(out, name + ".png"), "PNG"
    im.save()
    table[name] = name + ".png"
    mats.append((bpy.data.materials.new(name), (x0 / w, y0 / h, w / (x1 - x0), h / (y1 - y0)), win))
for f in bm.faces:
    _, (x, y, sx, sy), win = mats[home[f.index]]
    f.material_index = home[f.index]
    if win:
        for l in f.loops:
            l[uvl].uv = ((l[uvl].uv.x - x) * sx, (l[uvl].uv.y - y) * sy)
print("faces per texture:", {parts[p][0]: sum(1 for q in home.values() if q == p) for p in range(len(parts))})
me.materials.clear()  # before the faces are written: clearing puts every face on the first material
for m, _, _ in mats:
    me.materials.append(m)
bm.to_mesh(me)
total = len(bm.faces)
bm.free()
assert len({p.material_index for p in me.polygons}) == len(mats)
print("triangles:", total, "height:", round(height, 3))

for o in bpy.data.objects:
    o.select_set(o in (body, rig))
bpy.context.view_layer.objects.active = rig
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "source.glb"), export_format="GLB", use_selection=True, export_materials="EXPORT",
                          export_image_format="NONE", export_animations=False, export_skins=True, export_morph=False, export_yup=True,
                          export_influence_nb=4, export_tangents=False, export_def_bones=False)
with open(os.path.join(out, "textures.json"), "w") as f:
    json.dump(table, f)
with open(os.path.join(out, "height.txt"), "w") as f:
    f.write(f"{height:.4f}")
print("WROTE", out)
