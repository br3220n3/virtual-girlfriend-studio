import io, sys, numpy as np
from pygltflib import GLTF2
from PIL import Image, ImageFilter
src, dst = sys.argv[1], sys.argv[2]
g = GLTF2().load(src); blob = bytearray(g.binary_blob())
def img(name):
    i = [k for k, im in enumerate(g.images) if im.name == name][0]
    bv = g.bufferViews[g.images[i].bufferView]
    return i, Image.open(io.BytesIO(bytes(blob[bv.byteOffset: bv.byteOffset + bv.byteLength])))
def put(i, pil, fmt):
    global blob
    buf = io.BytesIO(); pil.save(buf, fmt, **({"quality": 90} if fmt == "JPEG" else {})); data = buf.getvalue()
    blob += b"\0" * ((-len(blob)) % 4)
    bv = g.bufferViews[g.images[i].bufferView]; bv.byteOffset = len(blob); bv.byteLength = len(data); blob += data
fi, face = img("face"); F = np.asarray(face.convert("RGB")).astype(np.float32)
W = F.shape[1]
scalp = F[int(0.02 * W):int(0.08 * W), int(0.35 * W):int(0.65 * W)].reshape(-1, 3)
col = np.median(scalp, 0); print("colore cuoio capelluto", col)
hi, hair = img("hair"); H = np.asarray(hair.convert("RGBA")).astype(np.float32)
rng = np.random.default_rng(3)
# variazione a fili: rumore allungato in verticale
n = rng.normal(0, 1, (H.shape[0] // 8, H.shape[1])).repeat(8, 0)
n = np.asarray(Image.fromarray(((n * 0.5 + 0.5).clip(0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1))).astype(np.float32) / 255
k = (0.8 + 0.4 * n)[..., None]
H[..., :3] = np.clip(col[None, None] * 1.05 * k, 0, 255)
put(hi, Image.fromarray(H.astype(np.uint8), "RGBA"), "PNG")
g.buffers[0].byteLength = len(blob); g.set_binary_blob(bytes(blob)); g.save_binary(dst); print("ok")
