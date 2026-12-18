# Dipinge le sopracciglia nella texture del viso (proiettando le schede delle sopracciglia sulle UV del viso)
# e toglie la mesh delle schede dal GLB.
import io, sys, numpy as np
from pygltflib import GLTF2
from scipy.spatial import cKDTree
from PIL import Image, ImageDraw, ImageFilter

src, dst = sys.argv[1], sys.argv[2]
g = GLTF2().load(src)
blob = g.binary_blob()

def acc(i):
    a = g.accessors[i]; bv = g.bufferViews[a.bufferView]
    n = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a.componentType]
    k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a.type]
    off = (bv.byteOffset or 0) + (a.byteOffset or 0)
    return np.frombuffer(blob, n, a.count * k, off).reshape(a.count, k) if k > 1 else np.frombuffer(blob, n, a.count, off)

mesh_by = {m.name: m for m in g.meshes}
face = mesh_by["SKM_NoraMH_FaceMesh_LOD0"]
skin = [p for p in face.primitives if g.materials[p.material].name == "Nora_Pelle_Viso"][0]
fpos = acc(skin.attributes.POSITION); fuv = acc(skin.attributes.TEXCOORD_0)
brow = mesh_by["Eyebrows_M_SlightArch_CardsMesh_Group0_LOD1"].primitives[0]
bpos = acc(brow.attributes.POSITION); bidx = acc(brow.indices)
tree = cKDTree(fpos)
d, near = tree.query(bpos, k=3)
w = 1 / np.maximum(d, 1e-6); w /= w.sum(1, keepdims=True)
buv = (fuv[near] * w[..., None]).sum(1)
print("distanza media schede-pelle (m):", float(d[:, 0].mean()))

img_i = g.materials[skin.material].pbrMetallicRoughness.baseColorTexture.index
im_idx = g.textures[img_i].source
bv = g.bufferViews[g.images[im_idx].bufferView]
face_img = Image.open(io.BytesIO(blob[bv.byteOffset: bv.byteOffset + bv.byteLength])).convert("RGB")
W, H = face_img.size
mask = Image.new("L", (W, H), 0); dr = ImageDraw.Draw(mask)
tris = bidx.reshape(-1, 3)
for t in tris:
    pts = [(float(buv[i, 0] * W), float(buv[i, 1] * H)) for i in t]
    dr.polygon(pts, fill=255)
mask = mask.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(W / 350))
rng = np.random.default_rng(5)
hairs = rng.random((H // 3 + 1, W)).repeat(3, 0)[:H]
hairs = np.asarray(Image.fromarray((hairs * 255).astype(np.uint8)).rotate(20).filter(ImageFilter.GaussianBlur(0.6))).astype(np.float32) / 255
mask = Image.fromarray((np.asarray(mask).astype(np.float32) * (0.7 + 0.45 * hairs)).clip(0, 255).astype(np.uint8))
arr = np.asarray(face_img).astype(np.float32)
m = np.asarray(mask).astype(np.float32)[..., None] / 255 * 0.55
brown = np.array([120, 60, 35], np.float32)
# moltiplica: scurisce mantenendo la grana della pelle
out = arr * (1 - m) + (arr * brown / 255 * 1.1) * m
new = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
buf = io.BytesIO(); new.save(buf, "JPEG", quality=90)
new.save("/home/claude/work/face_brows.jpg")
data = buf.getvalue()

# ricostruisce il blob: sostituisce l'immagine del viso e accoda
start = bv.byteOffset
newblob = bytearray(blob)
pad = (-len(newblob)) % 4; newblob += b"\0" * pad
bv.byteOffset = len(newblob); bv.byteLength = len(data); newblob += data
# toglie il nodo delle sopracciglia dalla scena
bn = [i for i, n in enumerate(g.nodes) if n.name.startswith("Eyebrows")][0]
for sc in g.scenes:
    sc.nodes = [n for n in sc.nodes if n != bn]
for n in g.nodes:
    if n.children: n.children = [c for c in n.children if c != bn]
pad = (-len(newblob)) % 4; newblob += b"\0" * pad
g.buffers[0].byteLength = len(newblob)
g.set_binary_blob(bytes(newblob))
g.save_binary(dst)
print("ok", dst)
