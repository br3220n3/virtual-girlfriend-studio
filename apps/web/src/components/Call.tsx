import { useEffect, useRef, useState } from 'react'
import { api, type Message } from '../api'
import { VoiceCall, type CallStatus } from '../voice/call'

type Props = {
  name: string
  userName: string
  conversationId: string
  onMessage: (m: Message) => void
  onClose: () => void
}

const STATUS: Record<CallStatus, string> = {
  connecting: 'Sta rispondendo…',
  listening: 'Ti ascolto',
  hearing: 'Ti sento…',
  thinking: 'Ci sta pensando…',
  speaking: 'Sta parlando',
  muted: 'Microfono spento',
  ended: 'Chiamata terminata',
}
const GREETINGS = (user: string) => [`Ehi, ${user}. Eccoti, finalmente.`, `Ciao, ${user}. Che bello sentirti.`, `${user}! Stavo giusto pensando a te.`]

export default function Call({ name, userName, conversationId, onMessage, onClose }: Props) {
  const [status, setStatus] = useState<CallStatus>('connecting')
  const [heard, setHeard] = useState('')
  const [says, setSays] = useState('')
  const [error, setError] = useState('')
  const [muted, setMuted] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const call = useRef<VoiceCall | null>(null)
  const face = useRef<HTMLButtonElement>(null)
  const message = useRef(onMessage)
  message.current = onMessage

  useEffect(() => {
    let closed = false
    let frame = 0
    const began = Date.now()
    const clock = window.setInterval(() => setSeconds(Math.floor((Date.now() - began) / 1000)), 1000)
    let lock: WakeLockSentinel | undefined
    navigator.wakeLock?.request('screen').then((l) => (closed ? void l.release() : (lock = l))).catch(() => undefined)

    ;(async () => {
      try {
        const { available } = await api.voice()
        if (closed) return
        if (!available) throw new Error(`Per la voce di ${name} manca la chiave di ElevenLabs: aggiungi VGS_ELEVENLABS_API_KEY nel file .env.`)
        const c = new VoiceCall(conversationId, {
          onStatus: setStatus,
          onHeard: (t) => {
            setHeard(t)
            setSays('')
            setError('')
          },
          onSays: setSays,
          onMessage: (m) => message.current(m),
          onError: setError,
        })
        call.current = c
        const draw = () => {
          face.current?.style.setProperty('--level', c.level().toFixed(3))
          frame = requestAnimationFrame(draw)
        }
        draw()
        const hello = GREETINGS(userName)
        await c.start(hello[Math.floor(Math.random() * hello.length)])
      } catch (e) {
        if (!closed) setError(e instanceof Error ? e.message : 'La chiamata non parte.')
      }
    })()

    return () => {
      closed = true
      cancelAnimationFrame(frame)
      window.clearInterval(clock)
      void lock?.release()
      call.current?.end()
      call.current = null
    }
  }, [conversationId, name, userName])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="call" role="dialog" aria-modal="true" aria-label={`Chiamata con ${name}`}>
      <div className="call-top">
        <strong>{name}</strong>
        <span className="muted">
          {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
        </span>
      </div>
      <button
        ref={face}
        type="button"
        className={`call-face ${status}`}
        onClick={() => call.current?.interrupt()}
        title={status === 'speaking' ? 'Tocca per interromperla' : undefined}
      >
        <img src="/api/images/reference" alt={name} />
      </button>
      <div className="call-status" aria-live="polite">
        {STATUS[status]}
      </div>
      <div className="call-text">
        {heard && <p className="call-heard">{heard}</p>}
        {says && <p>{says}</p>}
      </div>
      {error && <div className="error">{error}</div>}
      <div className="call-actions">
        <button
          type="button"
          className={muted ? 'on' : ''}
          aria-pressed={muted}
          onClick={() => {
            setMuted(!muted)
            call.current?.setMuted(!muted)
          }}
        >
          {muted ? 'Riattiva microfono' : 'Spegni microfono'}
        </button>
        <button type="button" className="hang" onClick={onClose}>
          Chiudi
        </button>
      </div>
      <p className="disclaimer">
        {name} è un'AI. L'audio non viene salvato: la trascrizione resta in chat come un normale messaggio.
      </p>
    </div>
  )
}
