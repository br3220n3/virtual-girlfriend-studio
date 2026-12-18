import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { buildNora, type LookColors, type LookShape, type NoraModel } from './noraModel'
import { buildRealNora, loadBody, type BodyData, type RealShape } from './noraReal'
import { buildMetaHuman, loadMetaHuman } from './noraMetaHuman'

export type View = 'figura' | 'viso'
export type Mode = 'metahuman' | 'cursori'

const VIEWS: Record<View, { target: [number, number, number]; dist: number }> = {
  figura: { target: [0, 0.88, 0], dist: 3.9 },
  viso: { target: [0, 1.58, 0.05], dist: 0.75 },
}
// La MetaHuman è alta 178 cm: il viso sta più in alto
const META_VIEWS: Record<View, { target: [number, number, number]; dist: number }> = {
  figura: { target: [0, 0.92, 0], dist: 4.1 },
  viso: { target: [0, 1.61, 0.04], dist: 0.75 },
}

type Scene = {
  renderer: THREE.WebGLRenderer
  scene: THREE.Scene
  camera: THREE.PerspectiveCamera
  controls: OrbitControls
  model: NoraModel | null
  goal: { target: THREE.Vector3; dist: number; level?: boolean } | null
  camLight: THREE.DirectionalLight
}

/** Visualizzatore: si gira col dito o col mouse, gira da solo finché non lo tocchi, sbatte le palpebre. */
export default function NoraViewer({ shape, colors, view, mode = 'cursori' }: { shape: LookShape & RealShape; colors: LookColors; view: View; mode?: Mode }) {
  const host = useRef<HTMLDivElement>(null)
  const s = useRef<Scene | null>(null)
  // Corpo realistico (MakeHuman); se il file non arriva si ripiega sulla statuina
  const [body, setBody] = useState<BodyData | 'fallback' | null>(null)
  useEffect(() => {
    loadBody().then(setBody, () => setBody('fallback'))
  }, [])
  // Nora MetaHuman: se il file non arriva si torna al modellino coi cursori
  const [meta, setMeta] = useState<THREE.Group | 'errore' | null>(null)
  useEffect(() => {
    if (mode === 'metahuman' && meta === null) loadMetaHuman().then(setMeta, () => setMeta('errore'))
  }, [mode, meta])
  const useMeta = mode === 'metahuman' && meta !== null && meta !== 'errore'

  useEffect(() => {
    const el = host.current!
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.05
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = THREE.PCFSoftShadowMap
    el.appendChild(renderer.domElement)

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(30, 1, 0.05, 50)
    camera.position.set(1.1, 1.3, 3.7)

    scene.add(new THREE.HemisphereLight('#ffe9f0', '#2a2030', 1.1))
    const key = new THREE.DirectionalLight('#fff3ea', 2.4)
    key.position.set(1.6, 3, 2.2)
    key.castShadow = true
    key.shadow.mapSize.set(1024, 1024)
    key.shadow.camera.near = 0.5
    key.shadow.camera.far = 8
    key.shadow.radius = 4
    key.shadow.bias = -0.0004
    key.shadow.normalBias = 0.02
    scene.add(key)
    const rim = new THREE.DirectionalLight('#d98ba7', 2)
    rim.position.set(-2, 2.2, -2.5)
    scene.add(rim)
    const fill = new THREE.DirectionalLight('#b9c8ff', 0.5)
    fill.position.set(-2, 1, 2)
    scene.add(fill)

    // Pedana tonda con ombra morbida
    const floor = new THREE.Mesh(
      new THREE.CircleGeometry(0.75, 64),
      new THREE.MeshStandardMaterial({ color: '#2a2532', roughness: 0.95 }),
    )
    floor.rotation.x = -Math.PI / 2
    floor.receiveShadow = true
    scene.add(floor)
    const ring = new THREE.Mesh(new THREE.RingGeometry(0.74, 0.76, 64), new THREE.MeshBasicMaterial({ color: '#9c5877' }))
    ring.rotation.x = -Math.PI / 2
    ring.position.y = 0.001
    scene.add(ring)

    // Luce morbida dal punto di vista: accesa solo per la MetaHuman, che ha occhi più incavati
    const camLight = new THREE.DirectionalLight('#fff1e6', 0)
    camLight.position.set(0, 0.3, 1)
    camera.add(camLight)
    scene.add(camera)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.enablePan = false
    controls.minDistance = 0.45
    controls.maxDistance = 4.5
    controls.maxPolarAngle = Math.PI * 0.62
    controls.autoRotate = true
    controls.autoRotateSpeed = 1.2
    controls.target.set(...VIEWS.figura.target)
    controls.addEventListener('start', () => {
      controls.autoRotate = false
      if (s.current) s.current.goal = null
    })

    const resize = () => {
      const { clientWidth: w, clientHeight: h } = el
      renderer.setSize(w, h)
      camera.aspect = w / Math.max(h, 1)
      camera.updateProjectionMatrix()
    }
    const ro = new ResizeObserver(resize)
    ro.observe(el)
    resize()

    s.current = { renderer, scene, camera, controls, model: null, goal: null, camLight }
    const clock = new THREE.Clock()
    let nextBlink = 2
    renderer.setAnimationLoop(() => {
      const t = clock.getElapsedTime()
      const st = s.current!
      if (st.goal) {
        // Avvicinamento morbido al viso o alla figura intera
        controls.target.lerp(st.goal.target, 0.12)
        const offset = camera.position.clone().sub(controls.target)
        offset.setLength(THREE.MathUtils.lerp(offset.length(), st.goal.dist, 0.12))
        // Sul viso la camera va all'altezza degli occhi, non dal basso
        if (st.goal.level) offset.y = THREE.MathUtils.lerp(offset.y, offset.length() * 0.05, 0.12)
        camera.position.copy(controls.target).add(offset)
        if (controls.target.distanceTo(st.goal.target) < 0.002 && Math.abs(offset.length() - st.goal.dist) < 0.002 && (!st.goal.level || Math.abs(offset.y - offset.length() * 0.05) < 0.005)) st.goal = null
      }
      if (st.model && st.model.eyes.length) {
        // Battito di ciglia (solo statuina)
        const blink = t > nextBlink ? Math.max(0.1, Math.abs(Math.cos((t - nextBlink) * 18))) : 1
        if (t > nextBlink + 0.18) nextBlink = t + 2.5 + Math.random() * 3
        st.model.eyes.forEach((e) => (e.scale.y = blink))
      }
      controls.update()
      renderer.render(scene, camera)
    })

    return () => {
      renderer.setAnimationLoop(null)
      ro.disconnect()
      controls.dispose()
      s.current?.model?.dispose()
      renderer.dispose()
      el.removeChild(renderer.domElement)
      s.current = null
    }
  }, [])

  // Ricostruisce il modellino quando cambia l'aspetto
  const key = useMeta ? 'metahuman' : JSON.stringify([shape, colors, body === null ? 0 : 1, mode === 'metahuman' && meta === null])
  useEffect(() => {
    const st = s.current
    if (!st || body === null) return
    // In attesa del file MetaHuman non si mostra la statuina, per non far vedere un cambio di modello
    if (mode === 'metahuman' && meta === null) return
    st.model?.dispose()
    if (st.model) st.scene.remove(st.model.root)
    st.model = useMeta ? buildMetaHuman(meta as THREE.Group) : body === 'fallback' ? buildNora(shape, colors) : buildRealNora(body, shape, colors)
    st.scene.add(st.model.root)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  useEffect(() => {
    const st = s.current
    if (!st) return
    const v = (useMeta ? META_VIEWS : VIEWS)[view]
    st.goal = { target: new THREE.Vector3(...v.target), dist: v.dist, level: useMeta && view === 'viso' }
    st.camLight.intensity = useMeta ? 1.2 : 0
  }, [view, useMeta])

  return (
    <div ref={host} className="nora3d" aria-label="Modellino 3D di Nora: trascina per girarlo">
      {mode === 'metahuman' && meta === null && <span className="nora3d-loading">Carico Nora MetaHuman…</span>}
      {mode === 'metahuman' && meta === 'errore' && <span className="nora3d-loading">Nora MetaHuman non disponibile: mostro il modellino coi cursori.</span>}
    </div>
  )
}
