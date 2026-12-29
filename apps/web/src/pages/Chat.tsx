import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, sendMessage, type Character, type Conversation, type Message, type User } from '../api'
import Call from '../components/Call'

export default function Chat({ user, character }: { user: User; character: Character }) {
  const [conversation, setConversation] = useState<Conversation | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState('')
  const [streaming, setStreaming] = useState<string | null>(null)
  const [shooting, setShooting] = useState(false)
  const [error, setError] = useState('')
  const [calling, setCalling] = useState(false)
  const bottom = useRef<HTMLDivElement>(null)
  const name = character.sheet.name

  const opened = useRef(false)
  // Durante l'invio la chat non si ricarica da sola
  const busy = useRef(false)

  // Apre l'ultima conversazione, o ne crea una nuova (una sola volta, anche in StrictMode).
  useEffect(() => {
    if (opened.current) return
    opened.current = true
    ;(async () => {
      try {
        const list = await api.conversations()
        const conv = list[0] ?? (await api.newConversation())
        setConversation(conv)
        setMessages(await api.messages(conv.id))
      } catch {
        setError('Non riesco a caricare la conversazione.')
      }
    })()
  }, [])

  // Messaggi spontanei arrivati mentre l'app era in background o da una notifica: si ricarica la chat
  useEffect(() => {
    if (!conversation) return
    const refresh = async () => {
      if (document.visibilityState !== 'visible' || busy.current) return
      try {
        const list = await api.conversations()
        const conv = list[0] ?? conversation
        const fresh = await api.messages(conv.id)
        if (busy.current) return
        if (conv.id !== conversation.id) setConversation(conv)
        setMessages((prev) => (fresh.length !== prev.length || conv.id !== conversation.id ? fresh : prev))
      } catch {
        /* rete assente: riprova alla prossima occasione */
      }
    }
    const onSw = (e: MessageEvent) => {
      if (e.data?.type === 'vgs-new-message') void refresh()
    }
    document.addEventListener('visibilitychange', refresh)
    navigator.serviceWorker?.addEventListener('message', onSw)
    return () => {
      document.removeEventListener('visibilitychange', refresh)
      navigator.serviceWorker?.removeEventListener('message', onSw)
    }
  }, [conversation])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streaming, shooting])

  async function submit(e: FormEvent) {
    e.preventDefault()
    const text = draft.trim()
    if (!text || !conversation || streaming !== null) return
    setDraft('')
    setError('')
    busy.current = true
    setStreaming('')
    setShooting(false)
    await sendMessage(conversation.id, text, {
      onUser: (m) => setMessages((prev) => [...prev, m]),
      onToken: (t) => setStreaming((prev) => (prev ?? '') + t),
      onPhoto: () => setShooting(true),
      onDone: (m) => {
        setMessages((prev) => [...prev, m])
        setStreaming(null)
      },
      onError: (msg) => {
        setError(msg)
        setStreaming(null)
      },
    })
      .catch(() => {
        setError('Connessione interrotta.')
        setStreaming(null)
      })
      .finally(() => {
        busy.current = false
      })
  }

  async function newChat() {
    const conv = await api.newConversation()
    setConversation(conv)
    setMessages([])
  }

  return (
    <>
      <section className="content">
        {messages.length === 0 && (
          <div className="welcome">
            <h1>Ciao, {user.display_name}. ❤️</h1>
            <p>Sono {name}. Raccontami com'è andata oggi… oppure parliamo di qualsiasi cosa ti passi per la testa.</p>
          </div>
        )}
        <div className="chat">
          {messages.map((m) => (
            <div key={m.id} className={m.role === 'user' ? 'msg me' : 'msg'}>
              <div className="meta">
                {m.role === 'user' ? user.display_name : name}
                {m.spontaneous_kind && <span className="spont-tag" title="Messaggio programmato dalle tue impostazioni, generato dall'AI"> · messaggio programmato</span>}
              </div>
              {m.content}
              {m.image_url && (
                <a className="photo" href={m.image_url} target="_blank" rel="noreferrer">
                  <img src={m.image_url} alt={`Foto di ${name}`} onLoad={() => bottom.current?.scrollIntoView()} />
                </a>
              )}
            </div>
          ))}
          {streaming !== null && (
            <div className="msg">
              <div className="meta">{name} · {shooting ? 'sta scattando la foto…' : 'sta scrivendo…'}</div>
              {streaming || '…'}
            </div>
          )}
          {error && <div className="error">{error}</div>}
          <div ref={bottom} />
        </div>
      </section>
      <form className="composer" onSubmit={submit}>
        <button type="button" className="ghost" onClick={newChat} title="Nuova conversazione">
          ＋
        </button>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Scrivi un messaggio…"
          autoComplete="off"
          maxLength={8000}
        />
        <button
          type="button"
          className="ghost"
          onClick={() => {
            busy.current = true
            setError('')
            setCalling(true)
          }}
          disabled={!conversation || streaming !== null}
          title={`Chiama ${name}`}
          aria-label={`Chiama ${name}`}
        >
          📞
        </button>
        <button disabled={streaming !== null || !draft.trim()}>Invia</button>
      </form>
      {calling && conversation && (
        <Call
          name={name}
          userName={user.display_name}
          conversationId={conversation.id}
          onMessage={(m) => setMessages((prev) => [...prev, m])}
          onClose={() => {
            busy.current = false
            setCalling(false)
          }}
        />
      )}
    </>
  )
}
