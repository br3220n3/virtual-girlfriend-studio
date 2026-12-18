import bpy, os, math, numpy as np, bmesh
from mathutils import Vector
D = r"C:\Progetti\NoraMH\export_web"
C = r"C:\Progetti\NoraMH\NoraMH\Content\Metahuman"
T = os.path.join(D, "tex"); os.makedirs(T, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)

def imp(p):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=p)
    return [o for o in bpy.data.objects if o not in before]

objs = imp(os.path.join(C, "SKM_NoraMH_BodyMesh.FBX")) + imp(os.path.join(C, "SKM_NoraMH_FaceMesh.FBX")) + imp(os.path.join(C, "NoraMH_Outfits.FBX"))
hair = imp(os.path.join(D, "Hair_L_Straight_CardsMesh_Group0_LOD1.fbx")) + imp(os.path.join(D, "Hair_L_Straight_CardsMesh_Group1_LOD1.fbx"))
brows = imp(os.path.join(D, "Eyebrows_M_SlightArch_CardsMesh_Group0_LOD1.fbx"))

# tieni solo LOD0 / mesh, togli armature e LOD
for o in list(bpy.data.objects):
    if o.type == "MESH" and any(f"_LOD{i}" in o.name for i in (1, 2, 3)) and "CardsMesh" not in o.name:
        bpy.data.objects.remove(o)
for o in list(bpy.data.objects):
    if o.type == "MESH":
        mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
        for m in list(o.modifiers): o.modifiers.remove(m)
        if o.data.shape_keys: o.shape_key_clear()
for o in list(bpy.data.objects):
    if o.type != "MESH": bpy.data.objects.remove(o)
bpy.ops.object.select_all(action="SELECT")
bpy.context.view_layer.objects.active = bpy.data.objects[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

def load(name): return bpy.data.images.load(os.path.join(D, name))
def resized(src, size, out, fmt="JPEG"):
    im = load(src); im.scale(size, size)
    im.filepath_raw = os.path.join(T, out); im.file_format = fmt; im.save()
    im2 = bpy.data.images.load(os.path.join(T, out)); return im2

def mat(name, img=None, color=(0.8, 0.8, 0.8, 1), rough=0.6, alpha_img=None, alpha_ch=0, clip=False, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if img:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = color
    if alpha_img:
        t2 = nt.nodes.new("ShaderNodeTexImage"); t2.image = alpha_img
        nt.links.new(t2.outputs["Alpha"], b.inputs["Alpha"])
        m.surface_render_method = "DITHERED" if clip else "BLENDED"
    m.use_backface_culling = False
    return m

# texture ridotte
face_im = resized("T_Head_LOD3_BC_VT.png", 2048, "face.jpg")
body_im = resized("T_Body_BC_VT.png", 1024, "body.jpg")
teeth_im = resized("T_Teeth_BC.png", 256, "teeth.jpg")

# occhio: sclera + iride al centro
def eye_img(iris_name, out):
    s = load("T_EyeScleraL_BC.png"); ir = load(iris_name)
    N = 512; s.scale(N, N); ir.scale(N, N)
    S = np.array(s.pixels[:]).reshape(N, N, 4); I = np.array(ir.pixels[:]).reshape(N, N, 4)
    yy, xx = np.mgrid[0:N, 0:N] / (N - 1) - 0.5
    r = np.sqrt(xx**2 + yy**2); R = 0.215; RB = 0.17
    sx = np.clip(((xx / (2 * R)) + 0.5) * (N - 1), 0, N - 1).astype(int)
    sy = np.clip(((yy / (2 * R)) + 0.5) * (N - 1), 0, N - 1).astype(int)
    w = np.clip((RB - r) / 0.012, 0, 1)[..., None]
    Ic = I[sy, sx].copy(); g = Ic[..., :3].mean(-1, keepdims=True)
    Ic[..., :3] = np.clip(g * np.array([0.95, 1.25, 0.95]), 0, 1)
    ring = np.clip(1 - np.abs(r - RB + 0.01) / 0.012, 0, 1)[..., None] * 0.6
    Ic[..., :3] *= (1 - ring)
    O = S * (1 - w) + Ic * w; O[..., 3] = 1
    o = bpy.data.images.new(out, N, N); o.pixels = O.ravel().tolist()
    o.filepath_raw = os.path.join(T, out); o.file_format = "JPEG"; o.save()
    return bpy.data.images.load(os.path.join(T, out))
IRIS_R = 0.16
eyeL = eye_img("T_EyeIrisL_BC.png", "eyeL.jpg"); eyeR = eye_img("T_EyeIrisR_BC.png", "eyeR.jpg")

# capelli: colore rame + copertura (canale R dell'atlas) come alpha
att = load("Hair_L_Straight_CardsAtlas_Attribute.png"); att.scale(1024, 1024)
A = np.array(att.pixels[:]).reshape(1024, 1024, 4)
H = np.zeros_like(A); H[..., 0], H[..., 1], H[..., 2] = 0.55, 0.20, 0.08; H[..., 3] = A[..., 0]
hi = bpy.data.images.new("hair", 1024, 1024, alpha=True); hi.pixels = H.ravel().tolist()
hi.filepath_raw = os.path.join(T, "hair.png"); hi.file_format = "PNG"; hi.save()
hair_im = bpy.data.images.load(os.path.join(T, "hair.png"))

M = {
 "face": mat("Nora_Pelle_Viso", face_im, rough=0.5),
 "body": mat("Nora_Pelle_Corpo", body_im, rough=0.55),
 "teeth": mat("Nora_Denti", teeth_im, rough=0.3),
 "eyeL": mat("Nora_OcchioSx", eyeL, rough=0.1), "eyeR": mat("Nora_OcchioDx", eyeR, rough=0.1),
 "cloth": mat("Nora_Canotta", None, (0.92, 0.92, 0.9, 1), rough=0.9),
 "short": mat("Nora_Short", None, (0.85, 0.86, 0.88, 1), rough=0.9),
 "hair": mat("Nora_Capelli", hair_im, rough=0.45, alpha_img=hair_im, clip=True),
 "brow": mat("Nora_Sopracciglia", None, (0.35, 0.13, 0.05, 1), rough=0.6),
}

report = []
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    me = o.data; n = o.name
    if "Hair_L" in n:
        # verifica UV: copertura media al centro di ogni faccia
        uv = me.uv_layers.get("UVmap_0") or me.uv_layers[0]
        me.uv_layers.active = uv
        cov = []
        for p in me.polygons[:2000]:
            c = sum((uv.data[li].uv for li in p.loop_indices), Vector((0, 0))) / len(p.loop_indices)
            x = int(min(max(c.x, 0), 0.999) * 1024); y = int(min(max(c.y, 0), 0.999) * 1024)
            cov.append(A[y, x, 0])
        report.append(f"{n} uv={uv.name} copertura_media={np.mean(cov):.2f}")
        for u in [u for u in me.uv_layers if u != uv]: me.uv_layers.remove(u)
        me.materials.clear(); me.materials.append(M["hair"]); continue
    if "Eyebrows" in n:
        me.materials.clear(); me.materials.append(M["brow"]); continue
    if "BodyMesh" in n:
        me.materials.clear(); me.materials.append(M["body"]); continue
    if "Outfits" in n:
        for i, s in enumerate(me.materials):
            me.materials[i] = M["short"] if (s and "Short" in s.name) else M["cloth"]
        continue
    if "FaceMesh" in n:
        bm = bmesh.new(); bm.from_mesh(me)
        names = [m.name if m else "" for m in me.materials]
        cnt = {}
        for f in bm.faces: cnt[f.material_index] = cnt.get(f.material_index, 0) + 1
        hs = max(cnt, key=cnt.get); names[hs] = "head_LOD3"
        kill = [f for f in bm.faces if not any(k in names[f.material_index] for k in ("head_LOD3", "teeth", "eyeLeft", "eyeRight"))]
        bmesh.ops.delete(bm, geom=kill, context="FACES"); bm.to_mesh(me); bm.free()
        for i, nm in enumerate(names):
            me.materials[i] = M["face"] if "head" in nm or nm == "" else M["teeth"] if "teeth" in nm else M["eyeL"] if "eyeLeft" in nm else M["eyeR"] if "eyeRight" in nm else M["face"]
for r in report: print("REPORT", r)
tot = 0
for o in bpy.data.objects:
    if o.type == "MESH":
        t = sum(len(p.vertices) - 2 for p in o.data.polygons); tot += t; print("OBJ", o.name, t)
print("TRIS TOTALI", tot)

bpy.ops.export_scene.gltf(filepath=os.path.join(D, "nora.glb"), export_format="GLB",
    export_draco_mesh_compression_enable=False, export_draco_mesh_compression_level=6,
    export_image_format="AUTO", export_apply=True, export_materials="EXPORT")
print("GLB", os.path.getsize(os.path.join(D, "nora.glb")))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(D, "nora_web.blend"))



