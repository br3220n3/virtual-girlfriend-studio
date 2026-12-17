// Modellino 3D stilizzato di Nora, costruito solo con forme geometriche di three.js:
// nessun asset esterno da scaricare né licenze da rispettare, e ogni parte segue i cursori.
import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'

export type LookColors = {
  hair: string
  eyes: string
  skin: string
  lips: string
  outfit: string
}

export type LookShape = {
  hair_length: number
  hair_wave: number
  bangs: boolean
  freckles: number
  height: number
  build: number
  makeup: 'nessuno' | 'naturale' | 'glam'
  outfit: 'abito' | 'casual' | 'sportivo'
}

// Proporzioni di base (metri circa, figura alta 1,70 prima della scala)
const HEAD_Y = 1.6
const R = 0.118
const HS = new THREE.Vector3(0.9, 1.1, 0.98) // il cranio è un'ellissoide
const SHOULDER_Y = 1.39
const HIP_Y = 0.86
const WAIST_Y = 1.06

const shade = (hex: string, k: number) => new THREE.Color(hex).multiplyScalar(k)

/** Generatore pseudo-casuale con seme: lentiggini e ciocche non cambiano a ogni ridisegno. */
function rng(seed: number) {
  return () => {
    seed = (seed * 16807) % 2147483647
    return (seed - 1) / 2147483646
  }
}

/** Sotto gli occhi la testa si stringe verso il mento: da sfera a viso. Lavora sulla sfera unitaria. */
function chin(v: THREE.Vector3) {
  const t = v.y < 0 ? Math.pow(-v.y, 1.5) : 0
  v.x *= 1 - 0.36 * t
  v.z *= 1 - 0.1 * t
  if (v.z > 0) v.z += 0.06 * t * v.z // mento appena in avanti
  return v
}

function headGeometry(r: number) {
  const g = new THREE.SphereGeometry(1, 64, 48)
  const pos = g.attributes.position
  const v = new THREE.Vector3()
  for (let i = 0; i < pos.count; i++) {
    chin(v.fromBufferAttribute(pos, i)).multiplyScalar(r)
    pos.setXYZ(i, v.x, v.y, v.z)
  }
  g.computeVertexNormals()
  return g
}

/** Punto e normale sulla superficie della testa: yaw 0 = davanti, pitch 0 = altezza degli occhi. */
function onHead(yaw: number, pitch: number, lift = 1) {
  const dir = chin(new THREE.Vector3(Math.cos(pitch) * Math.sin(yaw), Math.sin(pitch), Math.cos(pitch) * Math.cos(yaw)))
  const p = new THREE.Vector3(dir.x * R * HS.x, dir.y * R * HS.y, dir.z * R * HS.z).multiplyScalar(lift)
  const n = new THREE.Vector3(dir.x / HS.x, dir.y / HS.y, dir.z / HS.z).normalize()
  return { p: p.add(new THREE.Vector3(0, HEAD_Y, 0)), n }
}

function placeOnHead(mesh: THREE.Object3D, yaw: number, pitch: number, lift = 1) {
  const { p, n } = onHead(yaw, pitch, lift)
  mesh.position.copy(p)
  mesh.lookAt(p.clone().add(n))
  return mesh
}

function capsule(a: THREE.Vector3, b: THREE.Vector3, r: number, mat: THREE.Material) {
  const len = a.distanceTo(b)
  const m = new THREE.Mesh(new THREE.CapsuleGeometry(r, len, 8, 20), mat)
  m.position.copy(a).add(b).multiplyScalar(0.5)
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize())
  m.castShadow = true
  return m
}

/** Busto o abito: profilo (raggio, altezza) fatto girare attorno all'asse e schiacciato davanti-dietro. */
function lathe(profile: [number, number][], mat: THREE.Material, depth = 0.72) {
  const g = new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), 48)
  g.scale(1, 1, depth)
  const m = new THREE.Mesh(g, mat)
  m.castShadow = true
  return m
}

function body(look: LookShape, skin: THREE.Material, top: THREE.Material, bottom: THREE.Material, shoes: THREE.Material) {
  const g = new THREE.Group()
  const f = 0.86 + (look.build / 100) * 0.38 // corporatura: esile → formosa
  const curve = 0.9 + (look.build / 100) * 0.3

  // Gambe e braccia
  const legR = 0.052 * f
  for (const s of [-1, 1]) {
    const hip = new THREE.Vector3(s * 0.078 * f, HIP_Y, 0)
    const knee = new THREE.Vector3(s * 0.07, 0.47, 0.01)
    const ankle = new THREE.Vector3(s * 0.064, 0.09, 0)
    const legMat = look.outfit === 'abito' ? skin : bottom
    g.add(capsule(hip, knee, legR * (look.outfit === 'abito' ? 1 : 1.08), legMat))
    g.add(capsule(knee, ankle, legR * 0.78 * (look.outfit === 'abito' ? 1 : 1.12), legMat))
    const shoe = new THREE.Mesh(new THREE.SphereGeometry(0.05, 20, 12), shoes)
    shoe.scale.set(0.85, 0.6, 1.7)
    shoe.position.set(s * 0.064, 0.035, 0.04)
    shoe.castShadow = true
    g.add(shoe)

    const shoulder = new THREE.Vector3(s * 0.158 * f, SHOULDER_Y - 0.025, 0)
    const elbow = new THREE.Vector3(s * 0.205 * f, 1.12, -0.02)
    const wrist = new THREE.Vector3(s * 0.225 * f, 0.88, 0.03)
    const sleeve = look.outfit === 'abito' ? skin : top
    const armR = 0.036 * f * (look.outfit === 'abito' ? 1 : 1.18)
    g.add(capsule(shoulder, elbow, armR, sleeve))
    g.add(capsule(elbow, wrist, armR * 0.85, sleeve))
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.034, 16, 12), skin)
    hand.scale.set(0.75, 1.25, 0.55)
    hand.position.copy(wrist).add(new THREE.Vector3(0, -0.05, 0))
    hand.castShadow = true
    g.add(hand)
  }

  // Busto (pelle) e collo
  const torso: [number, number][] = [
    [0.001, HIP_Y - 0.06],
    [0.15 * f * curve, HIP_Y],
    [0.12 * f, WAIST_Y],
    [0.148 * f * curve, 1.23],
    [0.155 * f, 1.32],
    [0.14 * f, SHOULDER_Y],
    [0.08, SHOULDER_Y + 0.035],
    [0.036, SHOULDER_Y + 0.05],
    [0.001, SHOULDER_Y + 0.052],
  ]
  g.add(lathe(torso, skin))
  g.add(capsule(new THREE.Vector3(0, SHOULDER_Y, -0.005), new THREE.Vector3(0, HEAD_Y - 0.07, 0.0), 0.034, skin))

  // Vestiti: sempre coprenti
  const k = 1.06
  if (look.outfit === 'abito') {
    const dress: [number, number][] = [
      [0.001, 0.44],
      [0.26 * f, 0.45],
      [0.2 * f * curve, 0.68],
      [0.158 * f * curve, HIP_Y],
      [0.126 * f, WAIST_Y],
      [0.155 * f * curve, 1.23],
      [0.135 * f, 1.31],
      [0.001, 1.315],
    ]
    g.add(lathe(dress, top, 0.76))
    for (const s of [-1, 1]) {
      g.add(capsule(new THREE.Vector3(s * 0.08, 1.3, 0.07), new THREE.Vector3(s * 0.11, SHOULDER_Y + 0.02, 0), 0.007, top))
      g.add(capsule(new THREE.Vector3(s * 0.08, 1.3, -0.07), new THREE.Vector3(s * 0.11, SHOULDER_Y + 0.02, 0), 0.007, top))
    }
  } else {
    // Maglione / felpa fino ai fianchi
    const sweater: [number, number][] = [
      [0.001, HIP_Y - 0.07],
      [0.162 * f * curve, HIP_Y - 0.06],
      [0.14 * f * k, WAIST_Y],
      [0.16 * f * curve * k, 1.23],
      [0.165 * f * k, 1.33],
      [0.15 * f * k, SHOULDER_Y + 0.005],
      [0.09 * k, SHOULDER_Y + 0.045],
      [0.05, SHOULDER_Y + 0.062],
      [0.001, SHOULDER_Y + 0.062],
    ]
    g.add(lathe(sweater, top, 0.74))
    // Pantaloni: bacino
    g.add(lathe([[0.001, HIP_Y - 0.12], [0.155 * f * curve, HIP_Y - 0.1], [0.152 * f * curve, HIP_Y - 0.02], [0.001, HIP_Y - 0.01]], bottom))
    if (look.outfit === 'sportivo') {
      const hood = new THREE.Mesh(new THREE.TorusGeometry(0.075, 0.03, 12, 32), top)
      hood.rotation.x = Math.PI / 2 - 0.25
      hood.position.set(0, SHOULDER_Y + 0.04, -0.02)
      g.add(hood)
      const zip = capsule(new THREE.Vector3(0, HIP_Y - 0.05, 0.123 * f), new THREE.Vector3(0, SHOULDER_Y, 0.09), 0.004, shoes)
      g.add(zip)
    } else {
      const collar = new THREE.Mesh(new THREE.TorusGeometry(0.055, 0.016, 10, 28), top)
      collar.rotation.x = Math.PI / 2
      collar.position.set(0, SHOULDER_Y + 0.045, 0)
      g.add(collar)
    }
  }
  return g
}

function face(look: LookShape, c: LookColors, skin: THREE.Material) {
  const g = new THREE.Group()
  const head = new THREE.Mesh(headGeometry(R), skin)
  head.scale.copy(HS)
  head.position.y = HEAD_Y
  head.castShadow = true
  g.add(head)

  const white = new THREE.MeshStandardMaterial({ color: '#f7f3f0', roughness: 0.3 })
  const iris = new THREE.MeshStandardMaterial({ color: c.eyes, roughness: 0.7 })
  const dark = new THREE.MeshBasicMaterial({ color: '#120d0d' })
  const glint = new THREE.MeshBasicMaterial({ color: '#ffffff' })
  const brow = new THREE.MeshStandardMaterial({ color: shade(c.hair, 0.6), roughness: 0.8 })
  const eyes: THREE.Object3D[] = []
  for (const s of [-1, 1]) {
    const eye = new THREE.Group()
    const w = new THREE.Mesh(new THREE.SphereGeometry(0.0165, 24, 16), white)
    w.scale.set(1.3, 0.78, 0.42)
    const ir = new THREE.Mesh(new THREE.CircleGeometry(0.0092, 28), iris)
    ir.position.z = 0.0071
    const pu = new THREE.Mesh(new THREE.CircleGeometry(0.0042, 20), dark)
    pu.position.z = 0.0073
    const gl = new THREE.Mesh(new THREE.CircleGeometry(0.0019, 12), glint)
    gl.position.set(0.003, 0.003, 0.0076)
    eye.add(w, ir, pu, gl)
    // Linea superiore: più marcata col trucco
    const lidW = look.makeup === 'glam' ? 0.0032 : look.makeup === 'naturale' ? 0.0022 : 0.0014
    const lid = new THREE.Mesh(new THREE.TorusGeometry(0.0195, lidW, 6, 24, Math.PI * 0.82), dark)
    lid.rotation.z = Math.PI * 0.09 + (s > 0 ? 0.04 : -0.04)
    lid.scale.set(1.08, 0.55, 1)
    lid.position.set(0, -0.0035, 0.0045)
    if (look.makeup === 'glam') {
      const wing = new THREE.Mesh(new THREE.CapsuleGeometry(0.0035, 0.01, 4, 8), dark)
      wing.rotation.z = s * -1.0
      wing.position.set(s * 0.022, 0.005, 0.003)
      eye.add(wing)
    }
    eye.add(lid)
    placeOnHead(eye, s * 0.34, 0.03, 0.975)
    eyes.push(eye)
    g.add(eye)

    const b = new THREE.Mesh(new THREE.CapsuleGeometry(0.0028, 0.024, 4, 10), brow)
    placeOnHead(b, s * 0.35, 0.19, 1.005)
    b.rotateZ(Math.PI / 2 - s * 0.1)
    g.add(b)

    // Orecchie (spesso sotto i capelli)
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.02, 12, 10), skin)
    ear.scale.set(0.45, 1, 0.8)
    ear.position.set(s * R * HS.x * 0.98, HEAD_Y - 0.005, -0.01)
    g.add(ear)

    if (look.makeup !== 'nessuno') {
      const blush = new THREE.Mesh(
        new THREE.CircleGeometry(0.02, 20),
        new THREE.MeshBasicMaterial({ color: '#e07a86', transparent: true, opacity: look.makeup === 'glam' ? 0.3 : 0.18, depthWrite: false }),
      )
      placeOnHead(blush, s * 0.5, -0.2, 1.004)
      g.add(blush)
    }
  }

  const nose = new THREE.Mesh(new THREE.SphereGeometry(0.0095, 16, 12), skin)
  nose.scale.set(0.8, 1.25, 1)
  placeOnHead(nose, 0, -0.13, 1.0)
  g.add(nose)

  const lipMat = new THREE.MeshPhysicalMaterial({
    color: look.makeup === 'nessuno' ? shade('#c98e80', 0.95) : c.lips,
    roughness: look.makeup === 'glam' ? 0.25 : 0.45,
    clearcoat: look.makeup === 'glam' ? 0.6 : 0.1,
  })
  const upper = new THREE.Mesh(new THREE.SphereGeometry(0.01, 20, 12), lipMat)
  upper.scale.set(1.65, 0.42, 0.55)
  placeOnHead(upper, 0, -0.36, 0.995)
  const lower = new THREE.Mesh(new THREE.SphereGeometry(0.01, 20, 12), lipMat)
  lower.scale.set(1.4, 0.5, 0.6)
  placeOnHead(lower, 0, -0.41, 0.99)
  g.add(upper, lower)

  // Lentiggini: puntini su naso e zigomi, sempre negli stessi punti
  const n = Math.round((look.freckles / 100) * 60)
  if (n) {
    const rand = rng(7)
    const dot = new THREE.CircleGeometry(0.0021, 6)
    const parts: THREE.BufferGeometry[] = []
    for (let i = 0; i < n; i++) {
      const yaw = (rand() - 0.5) * 1.2
      const pitch = -0.08 - rand() * 0.2 + Math.abs(yaw) * 0.1
      if (Math.abs(yaw) < 0.12 && pitch > -0.12) continue
      const m = placeOnHead(new THREE.Object3D(), yaw, pitch, Math.abs(yaw) < 0.12 ? 1.03 : 1.003)
      m.updateMatrix()
      parts.push(dot.clone().applyMatrix4(m.matrix))
    }
    if (parts.length) {
      g.add(new THREE.Mesh(mergeGeometries(parts), new THREE.MeshBasicMaterial({ color: shade(c.skin, 0.55).lerp(new THREE.Color('#7a3b22'), 0.5), side: THREE.DoubleSide })))
    }
  }
  return { group: g, eyes }
}

/** Capelli: una calotta più tante ciocche a tubo che scendono e si aprono dietro le spalle. */
function hair(look: LookShape, color: string) {
  const g = new THREE.Group()
  const mat = new THREE.MeshPhysicalMaterial({ color, roughness: 0.5, sheen: 0.6, sheenColor: shade(color, 1.6), sheenRoughness: 0.4 })
  const cap = new THREE.Mesh(new THREE.SphereGeometry(R * 1.07, 48, 24, 0, Math.PI * 2, 0, Math.PI * 0.55), mat)
  cap.scale.copy(HS)
  cap.rotation.x = -0.5
  cap.position.y = HEAD_Y + 0.004
  cap.castShadow = true
  g.add(cap)

  const len = 0.04 + Math.pow(look.hair_length / 100, 1.6) * 0.86 // da pixie a sotto la vita
  const amp = (look.hair_wave / 100) * 0.032
  const freq = 2 + (look.hair_wave / 100) * 5
  const rand = rng(11)
  const strands: THREE.BufferGeometry[] = []
  const count = 260
  for (let i = 0; i < count; i++) {
    // Tutto intorno tranne il viso
    const yaw = 0.62 + (i / count) * (Math.PI * 2 - 1.24) + (rand() - 0.5) * 0.05
    const start = onHead(yaw, 0.3 + rand() * 0.4, 0.97).p
    const dir = new THREE.Vector2(Math.sin(yaw), Math.cos(yaw))
    const front = dir.y > 0 // ciocche ai lati del viso
    const phase = rand() * Math.PI * 2
    const jitter = (rand() - 0.5) * 0.02
    const myLen = len * (0.9 + rand() * 0.18) * (front ? 0.96 : 1)
    const pts: THREE.Vector3[] = []
    const steps = 14
    for (let s = 0; s <= steps; s++) {
      const t = s / steps
      const y = start.y - 0.02 - myLen * t
      // Sopra il collo resta aderente alla testa, poi si allarga sulle spalle e va dietro
      const headOut = R * 1.12 + t * 0.02
      let x = dir.x * headOut * HS.x
      let z = dir.y * headOut * HS.z
      const below2 = 1 - THREE.MathUtils.smoothstep(y, SHOULDER_Y - 0.06, SHOULDER_Y + 0.12)
      if (below2 > 0) {
        const bx = dir.x * 0.17 + jitter
        const bz = -0.12 - Math.max(0, -dir.y) * 0.05
        x = THREE.MathUtils.lerp(x, bx, below2)
        z = THREE.MathUtils.lerp(z, bz, below2)
      }
      const wave = Math.sin(t * freq * Math.PI + phase) * amp * Math.min(1, t * 3)
      x += Math.cos(yaw) * wave
      z -= Math.sin(yaw) * wave * 0.5
      pts.push(new THREE.Vector3(x, Math.max(y, start.y - myLen), z))
    }
    pts[0] = start
    const tube = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 28, 0.0095 + rand() * 0.005, 6, false)
    strands.push(tube)
  }
  if (look.bangs) {
    for (let i = 0; i < 28; i++) {
      const yaw = -0.62 + (i / 27) * 1.24
      const top = onHead(yaw * 0.6, 0.85, 1.05).p
      const mid = onHead(yaw * 0.9, 0.5, 1.09).p
      const tip = onHead(yaw * 1.15, 0.28 - Math.abs(yaw) * 0.12, 1.07).p
      strands.push(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([top, mid, tip]), 12, 0.009, 6, false))
    }
  }
  const mesh = new THREE.Mesh(mergeGeometries(strands), mat)
  mesh.castShadow = true
  g.add(mesh)
  return g
}

export type NoraModel = { root: THREE.Group; eyes: THREE.Object3D[]; dispose: () => void }

export function buildNora(look: LookShape, c: LookColors): NoraModel {
  const root = new THREE.Group()
  const skin = new THREE.MeshPhysicalMaterial({ color: c.skin, roughness: 0.62, sheen: 0.15, sheenColor: '#ffd9cc' })
  const satin = look.outfit === 'abito'
  const top = new THREE.MeshPhysicalMaterial({
    color: c.outfit,
    roughness: satin ? 0.32 : 0.85,
    sheen: satin ? 1 : 0.5,
    sheenColor: shade(c.outfit, 2.2),
    clearcoat: satin ? 0.35 : 0,
  })
  const bottom = new THREE.MeshStandardMaterial({ color: look.outfit === 'casual' ? '#3d5a80' : '#222227', roughness: 0.8 })
  const shoes = new THREE.MeshStandardMaterial({ color: look.outfit === 'sportivo' ? '#eeeeee' : '#1c1a1d', roughness: 0.4 })

  root.add(body(look, skin, top, bottom, shoes))
  const f = face(look, c, skin)
  root.add(f.group)
  root.add(hair(look, c.hair))

  // Altezza: 155-185 cm, la figura base è ~170
  const cm = 155 + ((look.height - 1) / 99) * 30
  root.scale.setScalar(cm / 170)

  return {
    root,
    eyes: f.eyes,
    dispose: () =>
      root.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          o.geometry.dispose()
          ;(Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => m.dispose())
        }
      }),
  }
}
