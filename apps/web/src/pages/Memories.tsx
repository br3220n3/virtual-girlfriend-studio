import { useCallback, useEffect, useState } from 'react'
import { api, type Memory, type MemoryCategory, type MemoryState } from '../api'

const CATEGORY_ORDER: MemoryCategory[] = ['fact', 'preference', 'episode', 'topic', 'temporary']
type Filter = 'all' | MemoryCategory | 'archived'

function day(iso: string) {
  return new Date(iso).toLocaleDateString('it-IT', { day: 'numeric', month: 'short', year: 'numeric' })
}

function Importance({ value, onChange }: { value: number; onChange?: (v: number) => void }) {
  return (
    <span className="stars" title={`Importanza ${value} su 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <button
          key={i}
          type="button"
          className={i <= value ? 'on' : ''}
          disabled={!onChange}
          onClick={() => onChange?.(i)}
          aria-label={`Importanza ${i}`}
        >
          ●
        </button>
      ))}
    </span>
  )
}

function MemoryItem({
  m,
  labels,
  onChanged,
  onDeleted,
}: {
  m: Memory
  labels: Record<MemoryCategory, string>
  onChanged: (m: Memory) => void
  onDeleted: (id: string) => void
}) {
  const [editing, setEditing] = useState(false)
  const [content, setContent] = useState(m.content)
  const [category, setCategory] = useState<MemoryCategory>(m.category)
  const [importance, setImportance] = useState(m.importance)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [busy, setBusy] = useState(false)

  async function run(fn: () => Promise<void>) {
    setBusy(true)
    try {
      await fn()
    } finally {
      setBusy(false)
    }
  }

  const save = () =>
    run(async () => {
      onChanged(await api.editMemory(m.id, { content: content.trim(), category, importance }))
      setEditing(false)
    })

  const archived = m.status === 'archived'
  return (
    <li className={`memory ${archived ? 'archived' : ''}`}>
      {editing ? (
        <div className="memory-edit">
          <textarea value={content} maxLength={500} rows={2} onChange={(e) => setContent(e.target.value)} />
          <div className="memory-row">
            <select value={category} onChange={(e) => setCategory(e.target.value as MemoryCategory)}>
              {CATEGORY_ORDER.map((c) => (
                <option key={c} value={c}>
                  {labels[c]}
                </option>
              ))}
            </select>
            <Importance value={importance} onChange={setImportance} />
            <span className="spacer" />
            <button className="action" onClick={() => setEditing(false)} disabled={busy}>
              Annulla
            </button>
            <button className="action primary" onClick={save} disabled={busy || content.trim().length < 3}>
              Salva
            </button>
          </div>
        </div>
      ) : (
        <>
          <p>{m.content}</p>
          <div className="memory-row">
            <Importance value={m.importance} />
            <span className="muted">
              {m.source === 'manual' ? 'aggiunto da te' : 'dalla chat'} · {day(m.created_at)}
              {m.use_count > 0 && ` · usato ${m.use_count} ${m.use_count === 1 ? 'volta' : 'volte'}`}
              {m.expires_at && ` · scade il ${day(m.expires_at)}`}
              {m.similarity !== null && ` · pertinenza ${Math.round(m.similarity * 100)}%`}
            </span>
            <span className="spacer" />
            <button className="link" onClick={() => setEditing(true)}>
              Modifica
            </button>
            <button
              className="link"
              disabled={busy}
              onClick={() => run(async () => onChanged(await api.editMemory(m.id, { status: archived ? 'active' : 'archived' })))}
            >
              {archived ? 'Riattiva' : 'Archivia'}
            </button>
            <button
              className={`link ${confirmDelete ? 'danger' : ''}`}
              disabled={busy}
              onBlur={() => setConfirmDelete(false)}
              onClick={() =>
                confirmDelete ? run(async () => (await api.deleteMemory(m.id), onDeleted(m.id))) : setConfirmDelete(true)
              }
            >
              {confirmDelete ? 'Sicuro? Elimina' : 'Elimina'}
            </button>
          </div>
        </>
      )}
    </li>
  )
}

export default function Memories({ name }: { name: string }) {
  const [state, setState] = useState<MemoryState | null>(null)
  const [items, setItems] = useState<Memory[]>([])
  const [query, setQuery] = useState('')
  const [searched, setSearched] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [adding, setAdding] = useState(false)
  const [draft, setDraft] = useState({ content: '', category: 'fact' as MemoryCategory, importance: 4 })
  const [confirmWipe, setConfirmWipe] = useState(false)

  const load = useCallback(async (q = '') => {
    setError('')
    try {
      const [st, list] = await Promise.all([api.memoryState(), api.memories(q)])
      setState(st)
      setItems(list)
      setSearched(q)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Errore nel caricamento dei ricordi')
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function act(fn: () => Promise<void>) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await fn()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Operazione non riuscita')
    } finally {
      setBusy(false)
    }
  }

  const toggle = () => act(async () => setState(await api.setMemoryEnabled(!state?.enabled)))

  const extract = () =>
    act(async () => {
      const r = await api.extractMemories()
      setNotice(
        r.errors.length
          ? `Non riuscito: ${r.errors[0]}`
          : `Fatto: ${r.added} nuovi, ${r.updated} aggiornati, ${r.archived} archiviati.`,
      )
      await load(searched)
    })

  const add = () =>
    act(async () => {
      const m = await api.addMemory({ ...draft, content: draft.content.trim() })
      setItems((prev) => [m, ...prev])
      setDraft({ ...draft, content: '' })
      setAdding(false)
      setState(await api.memoryState())
    })

  const wipe = () =>
    act(async () => {
      await api.deleteAllMemories()
      setConfirmWipe(false)
      await load()
      setNotice('Tutti i ricordi sono stati cancellati.')
    })

  const replace = (m: Memory) => setItems((prev) => prev.map((x) => (x.id === m.id ? { ...m, similarity: x.similarity } : x)))
  const remove = (id: string) => {
    setItems((prev) => prev.filter((x) => x.id !== id))
    api.memoryState().then(setState).catch(() => undefined)
  }

  const labels = state?.categories ?? ({} as Record<MemoryCategory, string>)
  const visible = items.filter((m) =>
    filter === 'archived' ? m.status === 'archived' : filter === 'all' ? true : m.category === filter && m.status === 'active',
  )
  const groups = searched
    ? [{ key: 'results', title: `Risultati per “${searched}”`, list: visible }]
    : filter === 'archived'
      ? [{ key: 'archived', title: 'Archiviati: restano qui, ma non vengono più usati', list: visible }]
      : CATEGORY_ORDER.map((c) => ({
          key: c,
          title: labels[c] ?? c,
          list: visible.filter((m) => m.category === c && (filter !== 'all' || m.status === 'active')),
        })).filter((g) => g.list.length > 0)

  return (
    <section className="content">
      <div className="welcome memory-head">
        <div>
          <h1>Cosa ricorda {name}</h1>
          <p>
            Ricordi estratti dalle vostre conversazioni ogni {state?.extract_every ?? '…'} messaggi, più quelli che aggiungi tu.
            Li usa quando c'entrano; quelli archiviati li ignora.
          </p>
        </div>
        {state && (
          <label className={`switch ${state.enabled ? 'on' : ''}`}>
            <input type="checkbox" checked={state.enabled} onChange={toggle} disabled={busy} />
            <span className="switch-track" aria-hidden />
            <span>{state.enabled ? 'Memoria accesa' : 'Memoria spenta'}</span>
          </label>
        )}
      </div>

      {state && (
        <p className="muted memory-stats">
          {state.active} attivi · {state.archived} archiviati
          {state.last_run &&
            ` · ultimo aggiornamento ${new Date(state.last_run.at).toLocaleString('it-IT', { dateStyle: 'short', timeStyle: 'short' })}` +
              (state.last_run.error ? ` (errore: ${state.last_run.error})` : ` (+${state.last_run.added}, ~${state.last_run.updated})`)}
          {state.enabled && state.pending_conversations > 0 && (
            <>
              {' · '}
              <button className="link" onClick={extract} disabled={busy}>
                Aggiorna adesso
              </button>
            </>
          )}
        </p>
      )}
      {!state?.enabled && state && (
        <p className="muted">Con la memoria spenta {name} non legge né usa i ricordi. Quelli salvati restano qui.</p>
      )}
      {notice && <p className="notice">{notice}</p>}
      {error && <p className="error">{error}</p>}

      <form
        className="memory-search"
        onSubmit={(e) => {
          e.preventDefault()
          act(() => load(query.trim()))
        }}
      >
        <input placeholder="Cerca per significato, es. “il mio cane”" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button className="action" disabled={busy}>
          Cerca
        </button>
        {searched && (
          <button
            type="button"
            className="action"
            onClick={() => {
              setQuery('')
              act(() => load())
            }}
          >
            Tutti
          </button>
        )}
      </form>

      <div className="chips">
        {(['all', ...CATEGORY_ORDER, 'archived'] as Filter[]).map((f) => (
          <button key={f} className={f === filter ? 'active' : ''} onClick={() => setFilter(f)}>
            {f === 'all' ? 'Tutti' : f === 'archived' ? 'Archiviati' : labels[f] ?? f}
          </button>
        ))}
      </div>

      {adding ? (
        <div className="card memory-new">
          <textarea
            autoFocus
            rows={2}
            maxLength={500}
            placeholder="Es. Andrea è allergico ai gatti"
            value={draft.content}
            onChange={(e) => setDraft({ ...draft, content: e.target.value })}
          />
          <div className="memory-row">
            <select value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value as MemoryCategory })}>
              {CATEGORY_ORDER.map((c) => (
                <option key={c} value={c}>
                  {labels[c] ?? c}
                </option>
              ))}
            </select>
            <Importance value={draft.importance} onChange={(importance) => setDraft({ ...draft, importance })} />
            <span className="spacer" />
            <button className="action" onClick={() => setAdding(false)}>
              Annulla
            </button>
            <button className="action primary" onClick={add} disabled={busy || draft.content.trim().length < 3}>
              Salva ricordo
            </button>
          </div>
        </div>
      ) : (
        <button className="action" onClick={() => setAdding(true)}>
          + Aggiungi un ricordo
        </button>
      )}

      {groups.length === 0 && (
        <p className="muted memory-empty">
          {searched ? 'Nessun ricordo pertinente.' : `Ancora nessun ricordo qui. Parla con ${name}: dopo qualche messaggio li vedrai comparire.`}
        </p>
      )}
      {groups.map((g) => (
        <div key={g.key} className="memory-group">
          <h3>{g.title}</h3>
          <ul>
            {g.list.map((m) => (
              <MemoryItem key={m.id} m={m} labels={labels} onChanged={replace} onDeleted={remove} />
            ))}
          </ul>
        </div>
      ))}

      <div className="actions memory-footer">
        <a className="action" href="/api/memories/export" download="ricordi.json">
          Esporta (JSON)
        </a>
        <button
          className={`action ${confirmWipe ? 'danger' : ''}`}
          onClick={() => (confirmWipe ? wipe() : setConfirmWipe(true))}
          onBlur={() => setConfirmWipe(false)}
          disabled={busy || !state?.total}
        >
          {confirmWipe ? 'Confermi? Cancella tutti i ricordi' : 'Cancella tutti i ricordi'}
        </button>
      </div>
      <p className="disclaimer">
        La ricerca per significato gira sul tuo PC ({state?.embedding_model ?? 'modello locale'}). Al modello della chat arrivano
        solo i messaggi da elaborare e i ricordi pertinenti.
      </p>
    </section>
  )
}
