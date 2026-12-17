"""Prepara il corpo 3D realistico di Nora per il browser partendo dagli asset CC0 di MakeHuman.

Input (non nel repo, si scaricano una volta):
  - base.obj e rigs/default_weights.mhw da github.com/makehumancommunity/makehuman (makehuman/data)
  - targets.npz dal pacchetto PyPI makehuman==1.3.2 (makehuman/data/targets.npz)
Uso:  python build.py <cartella data di makehuman> <targets.npz> <cartella di uscita>
Uscita: nora-body.json (indice) + nora-body.bin (dati binari little-endian).
Unità: decimetri come MakeHuman (il browser scala a metri).
"""
import json
import sys
from pathlib import Path

import numpy as np

DATA, TARGETS, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
PARTS = ["body", "helper-l-eye", "helper-r-eye", "helper-l-eyelashes-1", "helper-l-eyelashes-2",
         "helper-r-eyelashes-1", "helper-r-eyelashes-2"]

# --- mesh base ---
V, faces, joints, grp = [], {}, {}, None
for line in open(DATA / "3dobjs/base.obj"):
    if line.startswith("v "):
        V.append([float(x) for x in line.split()[1:4]])
    elif line.startswith("g "):
        grp = line.split()[1]
    elif line.startswith("f "):
        idx = [int(p.split("/")[0]) - 1 for p in line.split()[1:]]
        faces.setdefault(grp, []).append(idx)
V = np.array(V)
z = np.load(TARGETS)


def target(name):
    d = np.zeros_like(V)
    i = z[f"targets/{name}.index"]
    d[i] = z[f"targets/{name}.vector"].astype(np.float64) * 1e-3
    return d


# Nora parte da donna, giovane adulta, peso e muscoli nella media
# Niente dettagli anatomici (il modello è sempre vestito) e un viso più vicino a quello di Nora:
# zigomi alti, mento affusolato, labbra piene, naso sottile, angoli della bocca all'insù.
FACE = {
    "breast/breast-point-decr": 1, "breast/nipple-point-decr": 1, "breast/nipple-size-decr": 1,
    "cheek/l-cheek-bones-incr": 0.6, "cheek/r-cheek-bones-incr": 0.6,
    "chin/chin-width-decr": 0.4, "chin/chin-triangle": 0.3, "chin/chin-prominent-decr": 0.2,
    "mouth/mouth-upperlip-volume-incr": 0.5, "mouth/mouth-lowerlip-volume-incr": 0.55,
    "mouth/mouth-angles-up": 0.45, "mouth/mouth-cupidsbow-incr": 0.4,
    "nose/nose-scale-horiz-decr": 0.35, "nose/nose-point-up": 0.3, "nose/nose-point-width-decr": 0.4,
    "eyes/l-eye-scale-incr": 0.2, "eyes/r-eye-scale-incr": 0.2,
    "eyes/l-eye-corner2-up": 0.35, "eyes/r-eye-corner2-up": 0.35,
    "eyebrows/eyebrows-angle-up": 0.3, "expression/units/caucasian/mouth-corner-puller": 0.2,
}
BASE = V + target("macrodetails/caucasian-female-young") + sum(target(t) * k for t, k in FACE.items())
U = "female-young-averagemuscle-averageweight"
MORPHS = {
    "weight_min": [("macrodetails/universal-female-young-averagemuscle-minweight", 1)],
    "weight_max": [("macrodetails/universal-female-young-averagemuscle-maxweight", 1)],
    "muscle_min": [("macrodetails/universal-female-young-minmuscle-averageweight", 1)],
    "muscle_max": [("macrodetails/universal-female-young-maxmuscle-averageweight", 1)],
    "height_min": [(f"macrodetails/height/{U}-minheight", 1)],
    "height_max": [(f"macrodetails/height/{U}-maxheight", 1)],
    "proportions": [(f"macrodetails/proportions/{U}-idealproportions", 1)],
    "cup_min": [(f"breast/{U}-mincup-averagefirmness", 1)],
    "cup_max": [(f"breast/{U}-maxcup-averagefirmness", 1)],
    "hips_min": [("measure/measure-hips-circ-decr", 1), ("buttocks/buttocks-volume-decr", 0.6)],
    "hips_max": [("measure/measure-hips-circ-incr", 1), ("buttocks/buttocks-volume-incr", 0.6)],
    "waist_min": [("measure/measure-waist-circ-decr", 1)],
    "waist_max": [("measure/measure-waist-circ-incr", 1)],
    "tone": [("stomach/stomach-tone-incr", 1)],
}

# --- solo i vertici usati dalle parti visibili ---
used = np.unique(np.concatenate([np.array(faces[p]).ravel() for p in PARTS]))
remap = -np.ones(len(V), dtype=np.int64)
remap[used] = np.arange(len(used))


def tris(part):
    out = []
    for f in faces[part]:
        f = remap[f]
        out += [[f[0], f[1], f[2]], [f[0], f[2], f[3]]] if len(f) == 4 else [f[:3]]
    return np.array(out, dtype=np.uint32)


# --- zone del corpo dai pesi dello scheletro (CC0) ---
W = json.load(open(DATA / "rigs/default_weights.mhw"))["weights"]


def zone(prefixes):
    w = np.zeros(len(V))
    for bone, pairs in W.items():
        if any(bone.startswith(p) for p in prefixes):
            for i, x in pairs:
                w[i] += x
    return np.clip(w, 0, 1)[used]


zones = {
    "arm_l": zone(["upperarm01.L", "upperarm02.L", "lowerarm01.L", "lowerarm02.L", "wrist.L", "finger", "metacarpal"]) ,
    "arm_r": zone(["upperarm01.R", "upperarm02.R", "lowerarm01.R", "lowerarm02.R", "wrist.R"]),
    "upperarm": zone(["upperarm01", "upperarm02"]),
    "lowerarm": zone(["lowerarm01", "lowerarm02", "wrist", "finger", "metacarpal"]),
    "upperleg": zone(["upperleg01", "upperleg02"]),
    "lowerleg": zone(["lowerleg01", "lowerleg02"]),
    "foot": zone(["foot", "toe"]),
    "head": zone(["head", "jaw", "eye", "oculi", "oris", "orbicularis", "levator", "risorius", "special", "tongue"]),
    "neck": zone(["neck"]),
}
# Le dita sono di entrambi i lati: si separano col segno della x
xs = BASE[used, 0]
fingers = zone(["finger", "metacarpal"])
zones["arm_l"] = np.clip(zone(["upperarm01.L", "upperarm02.L", "lowerarm01.L", "lowerarm02.L", "wrist.L"]) + fingers * (xs > 0), 0, 1)
zones["arm_r"] = np.clip(zones["arm_r"] + fingers * (xs < 0), 0, 1)


def centre(group):
    return BASE[np.unique(np.array(faces[group]).ravel())].mean(0)


anchors = {g.replace("joint-", ""): centre(g).round(4).tolist() for g in faces if g.startswith("joint-") and any(
    k in g for k in ["eye", "head", "neck", "mouth", "jaw", "shoulder", "elbow", "pelvis", "knee", "ankle", "clavicle", "spine"])}
# Il punto più alto del cranio
anchors["top"] = BASE[used][BASE[used, 1].argmax()].round(4).tolist()
# Labbra e punta del naso: i punti più avanzati sulla linea centrale del viso
P = BASE[used]
mid = np.abs(P[:, 0]) < 0.03
eye_y = anchors["l-eye"][1]
for name, lo, hi in [("lips", eye_y - 0.6, eye_y - 0.5), ("nose", eye_y - 0.3, eye_y - 0.2)]:
    band = np.nonzero(mid & (P[:, 1] > lo) & (P[:, 1] < hi))[0]
    anchors[name] = P[band[P[band, 2].argmax()]].round(4).tolist()
# Per seguire i morph nel browser: il vertice più vicino a ogni punto di riferimento
anchor_vertex = {k: int(np.linalg.norm(BASE[used] - np.array(v), axis=1).argmin()) for k, v in anchors.items()}

# --- file binario ---
blobs, index = [], {}


def add(name, arr):
    arr = np.ascontiguousarray(arr)
    off = sum(len(b) for b in blobs)
    blobs.append(arr.tobytes())
    index[name] = {"offset": off, "dtype": str(arr.dtype), "count": int(arr.size)}


add("position", BASE[used].astype(np.float32))
for p in PARTS:
    add(f"tris:{p}", tris(p))
for zname, w in zones.items():
    add(f"zone:{zname}", (w * 255).round().astype(np.uint8))
for mname, parts in MORPHS.items():
    d = sum(target(t) * k for t, k in parts)[used]
    nz = np.nonzero(np.abs(d).sum(1) > 1e-5)[0]
    add(f"morph:{mname}:index", nz.astype(np.uint16))
    add(f"morph:{mname}:delta", np.round(d[nz] * 1e3).clip(-32767, 32767).astype(np.int16))

bodyv = np.unique(tris("body"))
h = lambda P: float(P[bodyv, 1].max() - P[bodyv, 1].min())  # noqa: E731
heights = {"base": h(BASE[used])}
for k in ["height_min", "height_max"]:
    heights[k] = h(BASE[used] + sum(target(t) * w for t, w in MORPHS[k])[used])

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "nora-body.bin").write_bytes(b"".join(blobs))
meta = {"source": "MakeHuman 1.x assets (CC0): base.obj, targets, default_weights", "units": "dm",
        "vertices": int(len(used)), "buffers": index, "anchors": anchors, "anchor_vertex": anchor_vertex, "heights_dm": heights}
(OUT / "nora-body.json").write_text(json.dumps(meta, indent=1))
print(len(used), "vertici,", sum(len(b) for b in blobs) // 1024, "KB", heights)
