import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type Clip } from '../api'

type Props = { name: string; onMissing: () => void }

// Ritratto animato: la foto di riferimento resta ferma e ogni tanto parte una breve clip
// (sorriso, occhiolino...) sopra di lei. Un tocco sul ritratto ne fa partire una subito.
const MIN_PAUSE = 14000
const MAX_PAUSE = 28000

export default function AnimatedPortrait({ name, onMissing }: Props) {
  const [clips, setClips] = useState<Clip[]>([])
  const [current, setCurrent] = useState<Clip | null>(null)
  const [visible, setVisible] = useState(false)
  const video = useRef<HTMLVideoElement>(null)
  const last = useRef<string>('')
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => {
    api.clips().then(setClips).catch(() => setClips([]))
  }, [])

  const play = useCallback(() => {
    if (!clips.length || visible) return
    const pool = clips.length > 1 ? clips.filter((c) => c.name !== last.current) : clips
    const next = pool[Math.floor(Math.random() * pool.length)]
    last.current = next.name
    setCurrent(next)
  }, [clips, visible])

  // Pausa a caso tra una clip e l'altra; niente animazioni se il telefono chiede movimento ridotto
  useEffect(() => {
    if (!clips.length || visible) return
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    timer.current = window.setTimeout(() => {
      if (document.visibilityState === 'visible') play()
    }, MIN_PAUSE + Math.random() * (MAX_PAUSE - MIN_PAUSE))
    return () => window.clearTimeout(timer.current)
  }, [clips, visible, play])

  useEffect(() => {
    const v = video.current
    if (!v || !current) return
    v.currentTime = 0
    v.play().then(() => setVisible(true)).catch(() => setCurrent(null))
  }, [current])

  const end = () => {
    setVisible(false)
    window.setTimeout(() => setCurrent(null), 400)
  }

  return (
    <div className="portrait-anim" onClick={play} title={clips.length ? `Tocca per salutare ${name}` : undefined}>
      <img className="portrait" src="/api/images/reference" alt={`Ritratto di ${name}`} onError={onMissing} />
      {current && (
        <video
          ref={video}
          className={`portrait clip${visible ? ' on' : ''}`}
          src={current.url}
          muted
          playsInline
          preload="auto"
          onEnded={end}
          onError={end}
        />
      )}
    </div>
  )
}
