// Nora "realistica": corpo umano di MakeHuman (asset CC0) deformato dai cursori nel browser.
// I dati li prepara tools/nora3d/build.py: posizioni base, triangoli, zone del corpo e morph sparsi.
// Tutto avviene sulla CPU a ogni modifica: sono ~14mila vertici, bastano pochi millisecondi.
import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type { LookColors } from './noraModel'

export type RealShape = {
  hair_length: number
  hair_wave: number
  bangs: boolean
  freckles: number
  height: number
  build: number
  tone: number
  bust: number
  hips: number
  waist: number
  makeup: 'nessuno' | 'naturale' | 'glam'
  outfit: 'abito' | 'casual' | 'sportivo'
}

type Buffer = { offset: number; dtype: string; count: number }
type Meta = {
  vertices: number
  buffers: Record<string, Buffer>
  anchors: Record<string, [number, number, number]>
  anchor_vertex: Record<string, number>
  heights_dm: { base: number; height_min: number; height_max: number }
}

export type BodyData = {
  meta: Meta
  base: Float32Array
  tris: Record<string, Uint32Array>
  zones: Record<string, Float32Array>
  morphs: Record<string, { index: Uint16Array; delta: Int16Array }>
}

const PARTS = ['body', 'helper-l-eye', 'helper-r-eye', 'helper-l-eyelashes-1', 'helper-l-eyelashes-2', 'helper-r-eyelashes-1', 'helper-r-eyelashes-2']

let cache: Promise<BodyData> | null = null

export function loadBody(): Promise<BodyData> {
  cache ??= (async () => {
    const [meta, bin] = await Promise.all([
      fetch('/models/nora-body.json').then((r) => r.json() as Promise<Meta>),
      fetch('/models/nora-body.bin').then((r) => r.arrayBuffer()),
    ])
    const view = (name: string) => {
      const b = meta.buffers[name]
      const T = { float32: Float32Array, uint32: Uint32Array, uint16: Uint16Array, int16: Int16Array, uint8: Uint8Array }[b.dtype]!
      // slice: copia allineata, gli offset nel file non sono per forza multipli di 4
      return new T(bin.slice(b.offset, b.offset + b.count * T.BYTES_PER_ELEMENT))
    }
    const zones: Record<string, Float32Array> = {}
    const morphs: BodyData['morphs'] = {}
    for (const name of Object.keys(meta.buffers)) {
      const [kind, key, part] = name.split(':')
      if (kind === 'zone') zones[key] = Float32Array.from(view(name) as Uint8Array, (v) => v / 255)
      if (kind === 'morph' && part === 'index') morphs[key] = { index: view(name) as Uint16Array, delta: view(`morph:${key}:delta`) as Int16Array }
    }
    return {
      meta,
      base: view('position') as Float32Array,
      tris: Object.fromEntries(PARTS.map((p) => [p, view(`tris:${p}`) as Uint32Array])),
      zones,
      morphs,
    }
  })()
  return cache
}

export const heightCm = (h: number) => Math.round(155 + ((h - 1) / 99) * 30)

/** Pesi dei morph dai cursori 1-100 (50 = nella media). */
function weights(d: BodyData, s: RealShape): Record<string, number> {
  const w: Record<string, number> = { proportions: 0.7 }
  const side = (v: number, lo: string, hi: string, kLo = 1, kHi = 1) => {
    const t = (v - 50) / 50
    if (t < 0) w[lo] = -t * kLo
    else w[hi] = t * kHi
  }
  side(s.build, 'weight_min', 'weight_max', 0.9, 0.8)
  side(s.tone, 'muscle_min', 'muscle_max', 0.8, 0.6)
  w.tone = Math.max(0, (s.tone - 40) / 60)
  side(s.bust, 'cup_min', 'cup_max', 0.9, 0.75)
  side(s.hips, 'hips_min', 'hips_max', 0.8, 0.9)
  side(s.waist, 'waist_min', 'waist_max', 0.8, 0.7)
  // Altezza in centimetri esatti: la scheda MakeHuman è alta 160 cm, i morph portano a 124 e 233
  const { base, height_min, height_max } = d.meta.heights_dm
  const dm = heightCm(s.height) / 10
  if (dm >= base) w.height_max = (dm - base) / (height_max - base)
  else w.height_min = (base - dm) / (base - height_min)
  return w
}

function morphed(d: BodyData, s: RealShape) {
  const p = Float32Array.from(d.base)
  for (const [name, k] of Object.entries(weights(d, s))) {
    const m = d.morphs[name]
    if (!m || !k) continue
    for (let i = 0; i < m.index.length; i++) {
      const v = m.index[i] * 3
      p[v] += m.delta[i * 3] * 1e-3 * k
      p[v + 1] += m.delta[i * 3 + 1] * 1e-3 * k
      p[v + 2] += m.delta[i * 3 + 2] * 1e-3 * k
    }
  }
  return p
}

/** Il punto di riferimento spostato come il vertice più vicino. */
function anchor(d: BodyData, p: Float32Array, name: string) {
  const a = d.meta.anchors[name]
  const v = d.meta.anchor_vertex[name] * 3
  return new THREE.Vector3(a[0] + p[v] - d.base[v], a[1] + p[v + 1] - d.base[v + 1], a[2] + p[v + 2] - d.base[v + 2])
}

/** Dalla posa ad A (braccia larghe) a braccia rilassate lungo i fianchi. */
function relaxArms(d: BodyData, p: Float32Array) {
  for (const [zone, joint, sign] of [['arm_l', 'l-shoulder', -1], ['arm_r', 'r-shoulder', 1]] as const) {
    const c = anchor(d, p, joint)
    const w = d.zones[zone]
    const a = sign * 0.62
    for (let i = 0; i < w.length; i++) {
      // Un po' di peso anche all'attaccatura, così la spalla non si strappa
      const k = Math.min(1, w[i] * 1.05)
      if (k < 0.01) continue
      const x = p[i * 3] - c.x
      const y = p[i * 3 + 1] - c.y
      const ang = a * k
      p[i * 3] = c.x + x * Math.cos(ang) - y * Math.sin(ang)
      p[i * 3 + 1] = c.y + x * Math.sin(ang) + y * Math.cos(ang)
      // Le mani verso le cosce, non dentro
      p[i * 3 + 2] += 0.06 * k
    }
  }
}

function geometry(pos: Float32Array, index: Uint32Array) {
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3))
  g.setIndex(new THREE.BufferAttribute(index, 1))
  g.computeVertexNormals()
  return g
}

/** Triangoli del corpo i cui tre vertici soddisfano la maschera (per i vestiti). */
function subset(tris: Uint32Array, mask: (v: number) => boolean) {
  const out: number[] = []
  for (let t = 0; t < tris.length; t += 3) {
    if (mask(tris[t]) && mask(tris[t + 1]) && mask(tris[t + 2])) out.push(tris[t], tris[t + 1], tris[t + 2])
  }
  return new Uint32Array(out)
}

/** Levigatura di Taubin sui soli vertici del capo: il tessuto non segue i dettagli della pelle. */
function smooth(pos: Float32Array, index: Uint32Array, iterations: number) {
  const nbr = new Map<number, Set<number>>()
  const link = (a: number, b: number) => {
    let set = nbr.get(a)
    if (!set) nbr.set(a, (set = new Set()))
    set.add(b)
  }
  for (let t = 0; t < index.length; t += 3) {
    const [a, b, c] = [index[t], index[t + 1], index[t + 2]]
    link(a, b); link(b, a); link(b, c); link(c, b); link(a, c); link(c, a)
  }
  const verts = [...nbr.keys()]
  const tmp = new Float32Array(verts.length * 3)
  for (let it = 0; it < iterations * 2; it++) {
    const f = it % 2 ? -0.53 : 0.5 // Taubin: leviga senza restringere
    verts.forEach((v, k) => {
      let x = 0, y = 0, z = 0
      const set = nbr.get(v)!
      set.forEach((u) => {
        x += pos[u * 3]
        y += pos[u * 3 + 1]
        z += pos[u * 3 + 2]
      })
      const n = set.size
      tmp[k * 3] = pos[v * 3] + f * (x / n - pos[v * 3])
      tmp[k * 3 + 1] = pos[v * 3 + 1] + f * (y / n - pos[v * 3 + 1])
      tmp[k * 3 + 2] = pos[v * 3 + 2] + f * (z / n - pos[v * 3 + 2])
    })
    verts.forEach((v, k) => pos.set(tmp.subarray(k * 3, k * 3 + 3), v * 3))
  }
}

/** Un capo: gli stessi triangoli della pelle, spinti fuori lungo la normale e levigati. */
function garment(body: THREE.BufferGeometry, index: Uint32Array, offset: number, mat: THREE.Material, loose = 12) {
  const p = Float32Array.from(body.attributes.position.array as Float32Array)
  // Prima si leviga (il tessuto non entra negli incavi), poi si gonfia lungo le nuove normali
  if (loose) smooth(p, index, loose)
  const g = geometry(p, index)
  const nor = g.attributes.normal.array as Float32Array
  for (let i = 0; i < p.length; i++) p[i] += nor[i] * offset
  g.attributes.position.needsUpdate = true
  g.computeVertexNormals()
  const m = new THREE.Mesh(g, mat)
  m.castShadow = true
  return m
}

const shade = (hex: string, k: number) => new THREE.Color(hex).multiplyScalar(k)

function rng(seed: number) {
  return () => {
    seed = (seed * 16807) % 2147483647
    return (seed - 1) / 2147483646
  }
}

/** Gonna a campana: a ogni quota si gira attorno alle gambe e la si allarga verso il fondo. */
function skirt(p: Float32Array, legs: Uint8Array, top: number, bottom: number, flare: number, mat: THREE.Material) {
  const rings = 22
  const segs = 64
  const cx = 0
  let cz = 0
  let n = 0
  for (let i = 0; i < legs.length; i++) {
    if (legs[i] && p[i * 3 + 1] < top && p[i * 3 + 1] > top - 1) {
      cz += p[i * 3 + 2]
      n++
    }
  }
  cz /= Math.max(n, 1)
  const radius: number[][] = []
  for (let r = 0; r <= rings; r++) {
    const y = top - ((top - bottom) * r) / rings
    const row = new Array(segs).fill(0)
    for (let i = 0; i < legs.length; i++) {
      if (!legs[i]) continue
      const vy = p[i * 3 + 1]
      if (Math.abs(vy - y) > 0.45) continue
      const dx = p[i * 3] - cx
      const dz = (p[i * 3 + 2] - cz) * 1.15
      const ang = Math.atan2(dz, dx)
      const b = Math.floor(((ang + Math.PI) / (Math.PI * 2)) * segs) % segs
      row[b] = Math.max(row[b], Math.hypot(dx, dz))
    }
    radius.push(row)
  }
  // Inviluppo morbido: niente buchi tra le gambe, sempre più largo in basso
  const env: number[] = []
  for (let r = 0; r <= rings; r++) env.push(Math.max(...radius[Math.min(r, rings)]))
  for (let r = 1; r <= rings; r++) env[r] = Math.max(env[r], env[r - 1])
  const verts: number[] = []
  for (let r = 0; r <= rings; r++) {
    const t = r / rings
    const y = top - (top - bottom) * t
    const base = env[r] + 0.08 + t * t * flare
    for (let s = 0; s <= segs; s++) {
      const ang = (s / segs) * Math.PI * 2 - Math.PI
      // Ovale: più stretta davanti-dietro
      const fold = 1 + Math.sin(ang * 9 + r * 0.2) * 0.012 * t
      verts.push(cx + Math.cos(ang) * base * fold, y, cz + (Math.sin(ang) * base * fold * 0.82) / 1.15 + 0.05)
    }
  }
  const idx: number[] = []
  for (let r = 0; r < rings; r++) {
    for (let s = 0; s < segs; s++) {
      const a = r * (segs + 1) + s
      idx.push(a, a + segs + 1, a + 1, a + 1, a + segs + 1, a + segs + 2)
    }
  }
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(verts, 3))
  g.setIndex(idx)
  g.computeVertexNormals()
  const m = new THREE.Mesh(g, mat)
  m.castShadow = true
  return m
}

/** Capelli a ciocche: calotta sulla testa e ciocche che scendono dietro le spalle. */
function hair(s: RealShape, color: string, head: { c: THREE.Vector3; r: THREE.Vector3 }, shoulderY: number, backZ: number, shell: THREE.Mesh) {
  const g = new THREE.Group()
  const mat = new THREE.MeshPhysicalMaterial({ color, roughness: 0.48, sheen: 0.7, sheenColor: shade(color, 1.7), sheenRoughness: 0.35, side: THREE.DoubleSide })
  const R = head.r
  const on = (yaw: number, pitch: number, lift: number) =>
    new THREE.Vector3(
      head.c.x + Math.cos(pitch) * Math.sin(yaw) * R.x * lift,
      head.c.y + Math.sin(pitch) * R.y * lift,
      head.c.z + Math.cos(pitch) * Math.cos(yaw) * R.z * lift,
    )
  // Cuoio capelluto: la pelle della testa sopra l'attaccatura, gonfiata e levigata
  shell.material = mat
  g.add(shell)

  // Lunghezza in dm: da pixie (sopra le orecchie) a sotto la vita
  const len = 0.6 + Math.pow(s.hair_length / 100, 1.5) * 8.2
  const amp = (s.hair_wave / 100) * 0.32
  const freq = 2 + (s.hair_wave / 100) * 6
  const rand = rng(11)
  const strands: THREE.BufferGeometry[] = []
  const count = 800
  for (let i = 0; i < count; i++) {
    const yaw = 0.7 + (i / count) * (Math.PI * 2 - 1.4) + (rand() - 0.5) * 0.04
    const start = on(yaw, 0.25 + rand() * 0.5, 0.98)
    const dx = Math.sin(yaw)
    const dz = Math.cos(yaw)
    const phase = rand() * Math.PI * 2
    const jitter = (rand() - 0.5) * 0.25
    const myLen = len * (0.92 + rand() * 0.16)
    const pts: THREE.Vector3[] = []
    const steps = 18
    for (let k = 0; k <= steps; k++) {
      const t = k / steps
      const y = start.y - myLen * t
      const out = 1.1 + t * 0.15
      let x = head.c.x + dx * R.x * out
      let z = head.c.z + dz * R.z * out
      // Sotto le spalle i capelli vanno dietro la schiena, allargandosi un po'
      const below = 1 - THREE.MathUtils.smoothstep(y, shoulderY - 0.5, shoulderY + 1.0)
      if (below > 0) {
        x = THREE.MathUtils.lerp(x, dx * 1.55 + jitter, below)
        z = THREE.MathUtils.lerp(z, backZ - 0.25 - Math.max(0, -dz) * 0.35, below)
      }
      const wave = Math.sin(t * freq * Math.PI + phase) * amp * Math.min(1, t * 3)
      x += Math.cos(yaw) * wave
      z -= Math.sin(yaw) * wave * 0.5
      pts.push(new THREE.Vector3(x, y, z))
    }
    pts[0] = start
    strands.push(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 24, 0.04 + rand() * 0.03, 4, false))
  }
  if (s.bangs) {
    for (let i = 0; i < 70; i++) {
      const yaw = -0.75 + (i / 69) * 1.5
      const top = on(yaw * 0.5, 0.95, 1.02)
      const mid = on(yaw * 0.85, 0.55, 1.1)
      const tip = on(yaw * 1.1, 0.3 - Math.abs(yaw) * 0.15, 1.09)
      strands.push(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([top, mid, tip]), 12, 0.035, 4, false))
    }
  }
  const mesh = new THREE.Mesh(mergeGeometries(strands), mat)
  mesh.castShadow = true
  g.add(mesh)
  return g
}

export type RealModel = { root: THREE.Group; eyes: THREE.Object3D[]; dispose: () => void }

export function buildRealNora(d: BodyData, s: RealShape, c: LookColors): RealModel {
  const p = morphed(d, s)
  relaxArms(d, p)
  const root = new THREE.Group()
  const body = geometry(p, d.tris.body)

  // --- pelle con trucco e labbra dipinti nei colori dei vertici ---
  const n = p.length / 3
  const col = new Float32Array(n * 3)
  const skin = new THREE.Color(c.skin)
  const lips = new THREE.Color(s.makeup === 'nessuno' ? shade(c.skin, 0.78).lerp(new THREE.Color('#c27a74'), 0.45) : c.lips)
  const blush = new THREE.Color('#d9707e')
  const lipC = anchor(d, p, 'lips')
  const eyeL = anchor(d, p, 'l-eye')
  const eyeR = anchor(d, p, 'r-eye')
  const tmp = new THREE.Color()
  const nz = body.attributes.normal.array as Float32Array
  for (let i = 0; i < n; i++) {
    tmp.copy(skin)
    const x = p[i * 3], y = p[i * 3 + 1], z = p[i * 3 + 2]
    if (z > lipC.z - 0.16 && Math.abs(y - lipC.y) < 0.12) {
      const e = Math.pow(x / 0.21, 2) + Math.pow((y - lipC.y + 0.01) / 0.075, 2)
      if (e < 1.2) tmp.lerp(lips, THREE.MathUtils.clamp((1.2 - e) / 0.45, 0, 1) * (s.makeup === 'nessuno' ? 0.5 : 0.9))
    }
    if (s.makeup !== 'nessuno') {
      for (const eye of [eyeL, eyeR]) {
        const e = Math.hypot((x - eye.x * 1.35) / 0.4, (y - eye.y + 0.45) / 0.3)
        if (e < 1 && nz[i * 3 + 2] > 0.2) tmp.lerp(blush, Math.pow(1 - e, 2) * (s.makeup === 'glam' ? 0.35 : 0.22))
      }
    }
    col.set([tmp.r, tmp.g, tmp.b], i * 3)
  }
  body.setAttribute('color', new THREE.BufferAttribute(col, 3))
  const skinMat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.62 })
  const bodyMesh = new THREE.Mesh(body, skinMat)
  bodyMesh.castShadow = true
  root.add(bodyMesh)

  // --- occhi: bianco, iride e pupilla colorati sulla sfera dell'occhio ---
  const eyes: THREE.Object3D[] = []
  for (const [part, eye] of [['helper-l-eye', eyeL], ['helper-r-eye', eyeR]] as const) {
    const tri = d.tris[part]
    const g = geometry(p, tri)
    const used = new Set(tri)
    const centre = new THREE.Vector3()
    used.forEach((v) => centre.add(new THREE.Vector3(p[v * 3], p[v * 3 + 1], p[v * 3 + 2])))
    centre.divideScalar(used.size)
    const ec = new Float32Array(n * 3)
    const iris = new THREE.Color(c.eyes)
    const white = new THREE.Color('#f1ece8')
    const pupil = new THREE.Color('#0d0a0a')
    const v3 = new THREE.Vector3()
    used.forEach((v) => {
      v3.set(p[v * 3], p[v * 3 + 1], p[v * 3 + 2]).sub(centre).normalize()
      const k = v3.z // guarda dritto davanti
      const cc = k > 0.975 ? pupil : k > 0.9 ? iris.clone().lerp(pupil, (0.975 - k) * 2.5) : k > 0.88 ? iris.clone().lerp(white, 0.5) : white
      ec.set([cc.r, cc.g, cc.b], v * 3)
    })
    g.setAttribute('color', new THREE.BufferAttribute(ec, 3))
    const m = new THREE.Mesh(g, new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.15, clearcoat: 1 }))
    root.add(m)
    void eye
  }
  const lashMat = new THREE.MeshStandardMaterial({ color: '#2a1c18', roughness: 0.8, side: THREE.DoubleSide, transparent: true, opacity: 0.55 })
  for (const part of ['helper-l-eyelashes-1', 'helper-l-eyelashes-2', 'helper-r-eyelashes-1', 'helper-r-eyelashes-2']) {
    const lash = new THREE.Mesh(geometry(p, d.tris[part]), lashMat)
    lash.scale.setScalar(1)
    root.add(lash)
    eyes.push(lash)
  }

  // Sopracciglia: archi sottili sopra gli occhi
  const browMat = new THREE.MeshStandardMaterial({ color: shade(c.hair, 0.55), roughness: 0.9 })
  for (const [eye, sgn] of [[eyeL, 1], [eyeR, -1]] as const) {
    const pts = [-1, -0.5, 0, 0.5, 1].map(
      (t) => new THREE.Vector3(eye.x + t * 0.2 + sgn * 0.03, eye.y + 0.27 + (1 - t * t) * 0.05 - (t * sgn > 0 ? 0.02 : 0), eye.z + 0.36 - Math.abs(t) * 0.08 * (t * sgn > 0 ? 1.6 : 0.4)),
    )
    root.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 16, 0.016, 5, false), browMat))
  }

  // Lentiggini: puntini su naso e zigomi
  const nf = Math.round((s.freckles / 100) * 260)
  if (nf) {
    const rand = rng(7)
    const nose = anchor(d, p, 'nose')
    const bn = body.attributes.normal.array as Float32Array
    const dot = new THREE.CircleGeometry(0.009, 6)
    const parts: THREE.BufferGeometry[] = []
    const cands: number[] = []
    for (let i = 0; i < n; i++) {
      const x = p[i * 3], y = p[i * 3 + 1], z = p[i * 3 + 2]
      if (Math.abs(x) < 0.7 && y < nose.y + 0.25 && y > nose.y - 0.35 && z > nose.z - 0.55 && bn[i * 3 + 2] > 0.35 && d.zones.head[i] > 0.5) cands.push(i)
    }
    const o = new THREE.Object3D()
    for (let k = 0; k < nf && cands.length; k++) {
      const i = cands[Math.floor(rand() * cands.length)]
      const nv = new THREE.Vector3(bn[i * 3], bn[i * 3 + 1], bn[i * 3 + 2])
      o.position.set(p[i * 3], p[i * 3 + 1], p[i * 3 + 2]).addScaledVector(nv, 0.006)
      o.lookAt(o.position.clone().add(nv))
      o.scale.setScalar(0.6 + rand() * 0.8)
      o.updateMatrix()
      parts.push(dot.clone().applyMatrix4(o.matrix))
    }
    if (parts.length) root.add(new THREE.Mesh(mergeGeometries(parts), new THREE.MeshBasicMaterial({ color: shade(c.skin, 0.62).lerp(new THREE.Color('#9a5636'), 0.5), transparent: true, opacity: 0.55, depthWrite: false })))
  }

  // --- vestiti: sempre coprenti ---
  const z = d.zones
  const ys = (name: string) => anchor(d, p, name).y
  const waistY = ys('spine-2') - 0.2
  const hipTop = ys('spine-3')
  const chestTop = ys('spine-1') + 0.15
  const kneeY = ys('l-knee')
  const isHead = (v: number) => z.head[v] > 0.2 || z.neck[v] > 0.6
  const isArm = (v: number) => z.arm_l[v] + z.arm_r[v] > 0.35
  const isHand = (v: number) => z.lowerarm[v] > 0.3 && (p[v * 3 + 1] < ys('l-elbow') - 1.6)
  const isLeg = (v: number) => z.upperleg[v] + z.lowerleg[v] + z.foot[v] > 0.35
  const isFoot = (v: number) => z.foot[v] > 0.25 || p[v * 3 + 1] < ys('l-ankle') + 0.15
  const torso = (v: number) => !isHead(v) && !isArm(v) && !isLeg(v)
  const tri = d.tris.body

  const fabric = (color: string, satin = false) =>
    new THREE.MeshPhysicalMaterial({ color, roughness: satin ? 0.3 : 0.82, sheen: satin ? 1 : 0.6, sheenColor: shade(color, 2.2), sheenRoughness: satin ? 0.25 : 0.6, clearcoat: satin ? 0.4 : 0, side: THREE.DoubleSide })
  const top = fabric(c.outfit, s.outfit === 'abito')
  // Sottoveste: tiene coperto busto e bacino in ogni caso
  const base = (v: number) => (torso(v) || (isLeg(v) && p[v * 3 + 1] > hipTop - 1.6)) && p[v * 3 + 1] < chestTop + 0.2
  root.add(garment(body, subset(tri, base), 0.012, fabric(shade(c.outfit, 0.6).getStyle())))

  const legsMask = new Uint8Array(n)
  for (let i = 0; i < n; i++) legsMask[i] = isLeg(i) || (torso(i) && p[i * 3 + 1] < hipTop) ? 1 : 0

  if (s.outfit === 'abito') {
    const bodice = (v: number) => torso(v) && p[v * 3 + 1] < chestTop && p[v * 3 + 1] > hipTop - 1.2
    root.add(garment(body, subset(tri, bodice), 0.04, top))
    root.add(skirt(p, legsMask, hipTop - 0.3, kneeY - 1.2, 0.9, top))
    // Spalline sottili
    for (const sh of ['l-clavicle', 'r-clavicle']) {
      const a = anchor(d, p, sh)
      const sx = Math.sign(a.x)
      for (const dz of [1, -1]) {
        const curve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(sx * 0.75, chestTop - 0.05, a.z + dz * 0.75),
          new THREE.Vector3(sx * 0.95, a.y + 0.05, a.z + dz * 0.45),
          new THREE.Vector3(sx * 1.0, a.y + 0.32, a.z),
        ])
        root.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 12, 0.025, 5, false), top))
      }
    }
  } else {
    // Maglione o felpa: busto e braccia fino al polso
    const sweater = (v: number) => (torso(v) || (isArm(v) && !isHand(v))) && p[v * 3 + 1] > hipTop - 0.6
    root.add(garment(body, subset(tri, sweater), s.outfit === 'casual' ? 0.09 : 0.07, top))
    const pantsColor = s.outfit === 'casual' ? '#3f5f86' : '#1f1f25'
    const pants = (v: number) => (isLeg(v) || (torso(v) && p[v * 3 + 1] < waistY)) && !isFoot(v)
    root.add(garment(body, subset(tri, pants), s.outfit === 'casual' ? 0.06 : 0.03, fabric(pantsColor), 24))
  }
  // Scarpe
  const shoeMat = new THREE.MeshPhysicalMaterial({ color: s.outfit === 'sportivo' ? '#f2f2f2' : s.outfit === 'casual' ? '#e9e4dc' : '#1a1416', roughness: s.outfit === 'abito' ? 0.2 : 0.6, clearcoat: s.outfit === 'abito' ? 0.8 : 0 })
  root.add(garment(body, subset(tri, isFoot), 0.12, shoeMat, 90))

  // --- capelli ---
  const headIdx: number[] = []
  for (let i = 0; i < n; i++) if (z.head[i] > 0.9 && p[i * 3 + 1] > eyeL.y - 0.2) headIdx.push(i)
  const box = new THREE.Box3()
  headIdx.forEach((i) => box.expandByPoint(new THREE.Vector3(p[i * 3], p[i * 3 + 1], p[i * 3 + 2])))
  const hc = box.getCenter(new THREE.Vector3())
  const hr = box.getSize(new THREE.Vector3()).multiplyScalar(0.5)
  hc.y = eyeL.y + 0.05
  hr.y = box.max.y - hc.y
  hc.z -= 0.15
  hr.z *= 0.95
  let backZ = 0
  for (let i = 0; i < n; i++) if (torso(i) && Math.abs(p[i * 3 + 1] - chestTop) < 0.5) backZ = Math.min(backZ, p[i * 3 + 2])
  const scalp = (v: number) => {
    if (z.head[v] < 0.5) return false
    const x = p[v * 3], y = p[v * 3 + 1], zz = p[v * 3 + 2]
    const front = y > eyeL.y + 0.62 - (s.bangs ? 0.12 : 0)
    const back = zz < hc.z - 0.05 && y > lipC.y - 0.1
    const sides = Math.abs(x) > 0.6 && y > eyeL.y - 0.05 && zz < eyeL.z - 0.45
    return front || back || sides
  }
  const shell = garment(body, subset(tri, scalp), 0.12, skinMat, 4)
  root.add(hair(s, c.hair, { c: hc, r: hr }, ys('l-clavicle'), backZ, shell))

  // Da decimetri a metri, piedi a terra
  let minY = Infinity
  for (let i = 1; i < p.length; i += 3) minY = Math.min(minY, p[i])
  root.scale.setScalar(0.1)
  root.position.y = -minY * 0.1

  return {
    root,
    eyes,
    dispose: () =>
      root.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          o.geometry.dispose()
          ;(Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => m.dispose())
        }
      }),
  }
}
