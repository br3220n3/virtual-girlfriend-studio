import { useEffect, useState } from 'react'
import { api, type SpontaneousKind, type SpontaneousSettings, type SpontaneousState } from '../api'

const DAYS = ['Lun', 'Mar', 'Mer', 'Gio', 'Ven', 'Sab', 'Dom']

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const pad = '='.repeat((4 - (base64url.length % 4)) % 4)
  const raw = atob((base64url + pad).replace(/-/g, '+').replace(/_/g, '/'))
  const out = new Uint8Array(new ArrayBuffer(raw.length))
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i)
  return out
}

const pushSupported = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

/** Il service worker della PWA, se c'è (in sviluppo sul PC è spento). */
async function registration(): Promise<ServiceWorkerRegistration | null> {
  if (!pushSupported()) return null
  return (await navigator.serviceWorker.getRegistration()) ?? null
}

function when(iso: string | null): string {
  if (!iso) return 'nessuno: controlla giorni e orari'
  const d = new Date(iso)
  const today = new Date()
  const tomorrow = new Date(today)
  tomorrow.setDate(today.getDate() + 1)
  const time = d.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' })
  if (d.toDateString() === today.toDateString()) return `oggi verso le ${time}`
  if (d.toDateString() === tomorrow.toDateString()) return `domani verso le ${time}`
  return `${d.toLocaleDateString('it-IT', { weekday: 'long', day: 'numeric', month: 'long' })} verso le ${time}`
}

export default function Spontaneous({ name }: { name: string }) {
  const [state, setState] = useState<SpontaneousState | null>(null)
  const [form, setForm] = useState<SpontaneousSettings | null>(null)
  const [pause, setPause] = useState(false)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [device, setDevice] = useState<'checking' | 'on' | 'off' | 'unavailable' | 'denied'>('checking')

  function load(s: SpontaneousState) {
    setState(s)
    setForm({
      enabled: s.enabled, per_day: s.per_day, days: s.days, window_start: s.window_start, window_end: s.window_end,
      quiet_start: s.quiet_start, quiet_end: s.quiet_end, kinds: s.kinds, silent: s.silent,
    })
    setPause(Boolean(s.quiet_start && s.quiet_end))
  }

  useEffect(() => {
    api.spontaneous().then(load).catch(() => setError('Non riesco a leggere le impostazioni.'))
    ;(async () => {
      const reg = await registration()
      if (!reg) return setDevice('unavailable')
      if (Notification.permission === 'denied') return setDevice('denied')
      setDevice((await reg.pushManager.getSubscription()) ? 'on' : 'off')
    })().catch(() => setDevice('unavailable'))
  }, [])

  async function act(fn: () => Promise<void>) {
    setBusy(true)
    setError('')
    setNote('')
    try {
      await fn()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Operazione non riuscita.')
    } finally {
      setBusy(false)
    }
  }

  const save = (next: SpontaneousSettings) =>
    act(async () => {
      const body = pause ? next : { ...next, quiet_start: null, quiet_end: null }
      load(await api.setSpontaneous(body))
      setNote('Salvato.')
    })

  const enableDevice = () =>
    act(async () => {
      const reg = await registration()
      if (!reg || !state) throw new Error('Notifiche non disponibili qui.')
      const perm = await Notification.requestPermission()
      if (perm !== 'granted') {
        setDevice(perm === 'denied' ? 'denied' : 'off')
        throw new Error('Permesso per le notifiche non concesso.')
      }
      const sub =
        (await reg.pushManager.getSubscription()) ??
        (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(state.vapid_public_key) }))
      await api.subscribePush(sub.toJSON())
      setDevice('on')
      load(await api.spontaneous())
      setNote('Notifiche attive su questo dispositivo.')
    })

  const disableDevice = () =>
    act(async () => {
      const sub = await (await registration())?.pushManager.getSubscription()
      if (sub) {
        await api.unsubscribePush(sub.endpoint)
        await sub.unsubscribe()
      }
      setDevice('off')
      load(await api.spontaneous())
    })

  if (!form || !state) return <p className="muted">{error || 'Caricamento…'}</p>
  const set = (patch: Partial<SpontaneousSettings>) => setForm({ ...form, ...patch })
  const toggleDay = (d: number) => set({ days: form.days.includes(d) ? form.days.filter((x) => x !== d) : [...form.days, d].sort() })
  const toggleKind = (k: SpontaneousKind) =>
    set({ kinds: form.kinds.includes(k) ? form.kinds.filter((x) => x !== k) : [...form.kinds, k] })

  return (
    <>
      <div className="welcome memory-head">
        <div>
          <h1>Messaggi spontanei</h1>
          <p>
            {name} ti scrive per prima secondo le regole che scegli qui: non è un'iniziativa autonoma, è un messaggio
            programmato generato dall'AI. Lo trovi in chat e, se le attivi, come notifica sul telefono.
          </p>
        </div>
        <label className={`switch ${form.enabled ? 'on' : ''}`}>
          <input type="checkbox" checked={form.enabled} disabled={busy} onChange={() => save({ ...form, enabled: !form.enabled })} />
          <span className="switch-track" aria-hidden />
          {form.enabled ? 'Attivi' : 'Spenti'}
        </label>
      </div>

      {state.enabled && <p className="muted">Prossimo messaggio: {when(state.next_at)}.</p>}

      <div className="card spont-device">
        <h3>Notifiche su questo dispositivo</h3>
        {device === 'unavailable' && (
          <p>
            Qui non si possono attivare: apri {name} dal telefono (l'app installata, indirizzo Tailscale) e attivale da lì.
            Sul PC in sviluppo il service worker è spento.
          </p>
        )}
        {device === 'denied' && <p>Le notifiche sono bloccate per questo sito: sbloccale dalle impostazioni del browser (lucchetto accanto all'indirizzo).</p>}
        {(device === 'on' || device === 'off') && (
          <p>{device === 'on' ? 'Attive.' : 'Non attive.'} Dispositivi collegati in tutto: {state.devices}.</p>
        )}
        <div className="actions">
          {device === 'off' && <button disabled={busy} className="action primary" onClick={enableDevice}>Attiva le notifiche</button>}
          {device === 'on' && (
            <>
              <button className="action" disabled={busy} onClick={() => act(async () => {
                const r = await api.testPush()
                setNote(r.delivered ? 'Notifica di prova inviata.' : 'Nessun dispositivo l\'ha ricevuta: riattiva le notifiche.')
              })}>Notifica di prova</button>
              <button className="action" disabled={busy} onClick={disableDevice}>Disattiva qui</button>
            </>
          )}
        </div>
      </div>

      <div className="field">
        <span>Quanti al giorno, al massimo</span>
        <select value={form.per_day} onChange={(e) => set({ per_day: Number(e.target.value) })}>
          {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
      </div>

      <div className="field">
        <span>Giorni</span>
        <div className="chips">
          {DAYS.map((d, i) => (
            <button key={d} type="button" className={form.days.includes(i) ? 'chip on' : 'chip'} onClick={() => toggleDay(i)}>{d}</button>
          ))}
        </div>
      </div>

      <div className="field">
        <span>Fascia oraria</span>
        <div className="time-row">
          dalle <input type="time" value={form.window_start} onChange={(e) => set({ window_start: e.target.value })} />
          alle <input type="time" value={form.window_end} onChange={(e) => set({ window_end: e.target.value })} />
        </div>
      </div>

      <div className="field">
        <span>Pausa (es. ore di lavoro o riunioni)</span>
        <div className="time-row">
          <label className="check"><input type="checkbox" checked={pause} onChange={() => {
            setPause(!pause)
            if (!pause && !form.quiet_start) set({ quiet_start: '13:00', quiet_end: '14:00' })
          }} /> nessun messaggio</label>
          {pause && (
            <>
              dalle <input type="time" value={form.quiet_start ?? ''} onChange={(e) => set({ quiet_start: e.target.value })} />
              alle <input type="time" value={form.quiet_end ?? ''} onChange={(e) => set({ quiet_end: e.target.value })} />
            </>
          )}
        </div>
      </div>

      <div className="field">
        <span>Che tipo di messaggi</span>
        <div className="checks">
          {(Object.keys(state.kinds_catalog) as SpontaneousKind[]).map((k) => (
            <label key={k} className="check">
              <input type="checkbox" checked={form.kinds.includes(k)} onChange={() => toggleKind(k)} /> {state.kinds_catalog[k]}
            </label>
          ))}
        </div>
      </div>

      <div className="field">
        <span>Modalità silenziosa</span>
        <label className="check">
          <input type="checkbox" checked={form.silent} onChange={() => set({ silent: !form.silent })} /> notifiche senza suono né vibrazione
        </label>
      </div>

      <div className="actions">
        <button className="action primary" disabled={busy} onClick={() => save(form)}>Salva</button>
        <button className="action" disabled={busy} title="Usa una chiamata al modello AI" onClick={() => act(async () => {
          const r = await api.spontaneousNow()
          setNote(`Messaggio arrivato in chat${r.delivered ? ' e notificato' : ''}: «${r.content}»`)
        })}>Mandamene uno adesso</button>
      </div>
      {note && <p className="muted">{note}</p>}
      {error && <div className="error">{error}</div>}
      <div className="disclaimer">
        Regole anti-invadenza: mai fuori dalla fascia o nella pausa, almeno 2 ore tra un messaggio e l'altro, niente
        messaggi se state già chattando, e dopo 2 messaggi senza risposta si ferma finché non scrivi tu. Se il PC era
        spento all'ora prevista, quel messaggio salta. Le notifiche viaggiano cifrate.
      </div>
    </>
  )
}
