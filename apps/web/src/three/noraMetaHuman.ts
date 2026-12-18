// Nora MetaHuman: modello fisso fatto in Unreal (MetaHuman Creator) e alleggerito in Blender.
// Come si rigenera: tools/nora-metahuman/README.md. Il file è statico, i cursori non lo deformano.
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import type { NoraModel } from './noraModel'

export const METAHUMAN_URL = '/models/nora-metahuman.glb'

let cache: Promise<THREE.Group> | null = null

export function loadMetaHuman(): Promise<THREE.Group> {
  cache ??= new GLTFLoader().loadAsync(METAHUMAN_URL).then((g) => g.scene)
  cache.catch(() => (cache = null))
  return cache
}

export function buildMetaHuman(scene: THREE.Group): NoraModel {
  const root = new THREE.Group()
  const nora = scene.clone(true)
  nora.traverse((o) => {
    if (!(o instanceof THREE.Mesh)) return
    o.castShadow = true
    const mats = Array.isArray(o.material) ? o.material : [o.material]
    mats.forEach((m: THREE.MeshStandardMaterial) => {
      m.side = THREE.DoubleSide
      if (m.name.includes('Capelli')) {
        // Ciocche a schede: il ritaglio dalla trasparenza evita i problemi di ordinamento
        m.transparent = false
        m.alphaTest = 0.35
        m.alphaToCoverage = true
      }
      if (m.name.includes('Occhio')) m.roughness = 0.08
      if (m.name.includes('Sopracciglia')) {
        // Le schede delle sopracciglia sono a tinta unita: semitrasparenti si fondono con la pelle
        m.transparent = true
        m.opacity = 0.45
        m.depthWrite = false
      }
    })
  })
  // Piedi a terra, centrata
  const box = new THREE.Box3().setFromObject(nora)
  nora.position.y -= box.min.y
  root.add(nora)
  return {
    root,
    eyes: [],
    // Geometrie e texture sono condivise con la copia in cache: niente da liberare
    dispose: () => {},
  }
}
