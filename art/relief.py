"""Turns the Genie painting into a rigged 3D relief: a skinned mesh with ten bones, plus its cut-out texture.

Inputs (made once, see docs/ASSETS.md):
  crop.png    672x512 crop of public/scene/genie.jpeg, from x=240 y=0
  tout0-3.png the same crop, enlarged 4x in four overlapping tiles
  depth.png   depth estimated from the crop
  matte.png   background removed from the crop

    python relief.py <inputs> ../frontend/public
"""
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation, binary_fill_holes, distance_transform_edt, gaussian_filter, label, map_coordinates

src, out = Path(sys.argv[1]), Path(sys.argv[2])
W, H = 672, 512
UNIT = 5.6 / H                 # world units per pixel
PIVOT = (347, 430)             # this pixel becomes the origin

# --- silhouette: the depth map finds the whole body, the matte gives the fine edge
depth = np.asarray(Image.open(src / "depth.png").convert("L").resize((W, H)), float) / 255
matte = np.asarray(Image.open(src / "matte.png").convert("RGBA").resize((W, H)), float)[..., 3] / 255
solid = depth > .5
lab, n = label(solid)
solid = lab == np.bincount(lab.ravel())[1:].argmax() + 1
core = distance_transform_edt(solid) > 3
alpha = np.where(core & (matte < .9), 1, matte) * binary_dilation(solid, iterations=2)
holes = solid & (depth < .56) & (matte < .35)
alpha = np.where(holes, matte, alpha)
soft = gaussian_filter(solid.astype(float), 1.1)
alpha = np.maximum(alpha, np.clip((soft - .5) * 2.4, 0, 1) * (~holes))

# --- texture, enlarged art with the background colour bled out of the edge
big = np.zeros((H * 4, W * 4, 3)); wsum = np.zeros((H * 4, W * 4, 1))
for i, (x, y) in enumerate([(0, 0), (320, 0), (0, 240), (320, 240)]):
    im = np.asarray(Image.open(src / f"tout{i}.png").convert("RGB"), float)
    h, w = min(im.shape[0], (min(H, y + 272) - y) * 4), min(im.shape[1], (min(W, x + 352) - x) * 4)
    fx = np.minimum(1, np.minimum(np.arange(w) + 1, w - np.arange(w)) / 100)
    fy = np.minimum(1, np.minimum(np.arange(h) + 1, h - np.arange(h)) / 100)
    k = np.outer(fy, fx)[..., None] + 1e-4
    big[y * 4:y * 4 + h, x * 4:x * 4 + w] += im[:h, :w] * k; wsum[y * 4:y * 4 + h, x * 4:x * 4 + w] += k
rgb = np.asarray(Image.fromarray((big / wsum).clip(0, 255).astype(np.uint8)).resize((W * 2, H * 2), Image.LANCZOS), float)
A = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8)).resize((W * 2, H * 2), Image.LANCZOS), float) / 255
inside = A > .93
idx = distance_transform_edt(~inside, return_distances=False, return_indices=True)
bled = rgb[idx[0], idx[1]]
rgb = rgb * A[..., None] ** 2 + bled * (1 - A[..., None] ** 2)
Image.fromarray(np.dstack([rgb, A * 255]).clip(0, 255).astype(np.uint8), "RGBA").save(out / "models" / "genie-relief.webp", quality=88, alpha_quality=92, method=6)

# --- height field: estimated depth, plus roundness towards the silhouette, plus a little face modelling
m = binary_fill_holes(solid).astype(float)
near = distance_transform_edt(~solid, return_distances=False, return_indices=True)
d = depth[near[0], near[1]]
d = gaussian_filter(d, 2.4)
dt = distance_transform_edt(solid)
rounded = lambda r: np.sqrt(1 - (1 - np.clip(dt / r, 0, 1)) ** 2)
yy, xx = np.mgrid[0:H, 0:W].astype(float)
blob = lambda x, y, rx, ry: np.exp(-((xx - x) / rx) ** 2 - ((yy - y) / ry) ** 2)
z = (d - .62) * 2.6 + rounded(42) * .42
z += np.sqrt(np.clip(1 - ((xx - 350) / 78) ** 2 - ((yy - 140) / 105) ** 2, 0, 1)) * .5       # the head is an egg, not a card
z += .16 * blob(357, 168, 13, 17) + .05 * blob(352, 226, 26, 12) + .10 * blob(366, 100, 14, 18) - .05 * (blob(333, 151, 13, 10) + blob(377, 161, 12, 9))
z += .16 * (blob(300, 300, 48, 40) + blob(402, 300, 48, 40))                                  # chest
z = gaussian_filter(z, 1.6)

# --- grid, culled to the figure
STEP = 4
gx, gy = np.meshgrid(np.arange(0, W + 1, STEP), np.arange(0, H + 1, STEP))
keep = binary_dilation(alpha > .02, iterations=3)
cell = np.zeros((H // STEP, W // STEP), bool)
for j in range(H // STEP):
    for i in range(W // STEP):
        cell[j, i] = keep[j * STEP:(j + 1) * STEP, i * STEP:(i + 1) * STEP].any()
used = -np.ones(gx.shape, int); used_mask = np.zeros(gx.shape, bool)
for a in (0, 1):
    for b in (0, 1): used_mask[a:a + cell.shape[0], b:b + cell.shape[1]] |= cell
used[used_mask] = np.arange(used_mask.sum())
px, py = gx[used_mask].astype(float), gy[used_mask].astype(float)
pz = map_coordinates(z, [py.clip(0, H - 1), px.clip(0, W - 1)], order=1)
pos = np.stack([(px - PIVOT[0]) * UNIT, (PIVOT[1] - py) * UNIT, pz], 1).astype("<f4")
uv = np.stack([px / W, py / H], 1).astype("<f4")
tri = []
for j, i in zip(*np.nonzero(cell)):
    a, b, c, e = used[j, i], used[j, i + 1], used[j + 1, i], used[j + 1, i + 1]
    tri += [[a, c, b], [b, c, e]] if (i + j) % 2 else [[a, c, e], [a, e, b]]
tri = np.array(tri, "<u2")
assert len(pos) < 65536

# --- skeleton, in pixels: name, parent, head, and the segment the bone pulls on
BONES = [
    ("Root", None, (347, 430), [(347, 512), (347, 400)]),
    ("Chest", "Root", (347, 385), [(300, 340), (400, 340)]),
    ("Head", "Chest", (347, 240), [(350, 60), (350, 212)]),
    ("Feather", "Head", (366, 78), [(366, 12), (366, 66)]),
    ("ArmL", "Chest", (212, 262), [(190, 285), (135, 385)]),
    ("ForeL", "ArmL", (118, 402), [(105, 395), (80, 365)]),
    ("HandL", "ForeL", (74, 350), [(60, 320), (45, 262)]),
    ("ArmR", "Chest", (462, 268), [(478, 295), (515, 395)]),
    ("ForeR", "ArmR", (528, 418), [(545, 410), (580, 385)]),
    ("HandR", "ForeR", (592, 366), [(612, 330), (640, 300)]),
]
names = [b[0] for b in BONES]


def seg(p, q):
    p, q = np.array(p, float), np.array(q, float); v = q - p
    k = np.clip(((px - p[0]) * v[0] + (py - p[1]) * v[1]) / (v @ v), 0, 1)
    return np.hypot(px - p[0] - k * v[0], py - p[1] - k * v[1])


extra = {"Chest": [((262, 262), (262, 400)), ((432, 268), (432, 400)), ((262, 262), (432, 268))]}
reach = {"Chest": 1.25, "Root": 1.0, "Head": 1.35, "Feather": .8, "ArmL": 1.1, "ArmR": 1.1}
w = np.stack([1 / (np.minimum.reduce([seg(*b[3])] + [seg(*s) for s in extra.get(b[0], [])]) / reach.get(b[0], 1) + 2) ** 5 for b in BONES], 1)
beard = blob(350, 235, 26, 42)[py.clip(0, H - 1).astype(int), px.clip(0, W - 1).astype(int)] * (py > 205) * (py < 278)
hi = names.index("Head"); w /= w.sum(1, keepdims=True)
w = w * (1 - np.clip(beard * 1.6, 0, 1))[:, None]; w[:, hi] += np.clip(beard * 1.6, 0, 1)
arms = [names.index(x) for x in ("ArmL", "ForeL", "HandL", "ArmR", "ForeR", "HandR")]
w[:, arms] *= ((px < 232) | (px > 445))[:, None]             # sleeves of the waistcoat belong to the chest
order = np.argsort(-w, 1)[:, :4]
wt = np.take_along_axis(w, order, 1); wt /= wt.sum(1, keepdims=True)
wt = np.round(wt * 255).astype(int); wt[:, 0] += 255 - wt.sum(1)
joints, weights = order.astype("u1"), wt.astype("u1")

heads = {}
for name, _, (bx, by), _ in BONES:
    heads[name] = np.array([(bx - PIVOT[0]) * UNIT, (PIVOT[1] - by) * UNIT, float(z[min(by, H - 1), bx]) * .5])
nodes = [{"name": "Genie", "mesh": 0, "skin": 0}]
for name, parent, *_ in BONES:
    p = heads[name] - (heads[parent] if parent else 0)
    kids = [names.index(b[0]) + 1 for b in BONES if b[1] == name]
    nodes.append({"name": name, "translation": [round(float(v), 5) for v in p], **({"children": kids} if kids else {})})
ibm = np.stack([np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [*-heads[b], 1]]) for b in names]).astype("<f4")

blob_, views, acc = b"", [], []
def add(a, comp, typ, target=None, **k):
    global blob_
    blob_ += b"\0" * (-len(blob_) % 4)
    views.append({"buffer": 0, "byteOffset": len(blob_), "byteLength": a.nbytes, **({"target": target} if target else {})})
    acc.append({"bufferView": len(views) - 1, "componentType": comp, "count": a.size if typ == "SCALAR" else len(a), "type": typ, **k}); blob_ += a.tobytes()
    return len(acc) - 1
prim = {"attributes": {"POSITION": add(pos, 5126, "VEC3", 34962, min=pos.min(0).tolist(), max=pos.max(0).tolist()), "TEXCOORD_0": add(uv, 5126, "VEC2", 34962),
                       "JOINTS_0": add(joints, 5121, "VEC4", 34962), "WEIGHTS_0": add(weights, 5121, "VEC4", 34962, normalized=True)}, "indices": add(tri.ravel(), 5123, "SCALAR", 34963)}
ib = add(ibm.reshape(-1, 16), 5126, "MAT4")
g = {"asset": {"version": "2.0", "generator": "twiggy relief.py"}, "scene": 0, "scenes": [{"nodes": [0, 1]}], "nodes": nodes, "meshes": [{"name": "Genie", "primitives": [prim]}],
     "skins": [{"joints": list(range(1, len(BONES) + 1)), "inverseBindMatrices": ib, "skeleton": 1}], "buffers": [{"byteLength": len(blob_)}], "bufferViews": views, "accessors": acc}
j = json.dumps(g, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); blob_ += b"\0" * (-len(blob_) % 4)
(out / "models" / "genie-relief.glb").write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(blob_)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(blob_), 0x004E4942) + blob_)
print(len(pos), "vertices", len(tri), "triangles", (out / "models" / "genie-relief.glb").stat().st_size // 1024, "KB,", "texture", (out / "models" / "genie-relief.webp").stat().st_size // 1024, "KB")

# --- still cut-out for places without 3D: the same art, its waist dissolving
im = Image.open(out / "models" / "genie-relief.webp").convert("RGBA"); a = np.asarray(im).copy()
fade = np.clip((H * 2 - 20 - np.arange(H * 2)) / 230, 0, 1) ** 1.2
a[..., 3] = (a[..., 3] * fade[:, None]).astype(np.uint8)
Image.fromarray(a, "RGBA").save(out / "scene" / "genie.webp", quality=84, method=6)
