import { useEffect, useState } from 'react'
import { api, type Character, type Personality } from '../api'

// Modifica a mano di tratti, difetti, abitudini e ricordi di lei. Si salva tutto insieme in una
// nuova versione della scheda; le intensità si regolano poi con i cursori in cima alla pagina.

type Trait = Personality['traits'][number]

const fromCharacter = (c: Character): Personality => ({
  traits: c.sheet.traits.map((t) => ({ ...t })),
  flaws: c.sheet.flaws.map((f) => ({ ...f })),
  behaviors: [...(c.sheet.behaviors ?? [])],
  backstory: [...(c.sheet.backstory ?? [])],
})

function Lines({
  title,
  hint,
  placeholder,
  items,
  onChange,
}: {
  title: string
  hint: string
  placeholder: string
  items: string[]
  onChange: (v: string[]) => void
}) {
  const [draft, setDraft] = useState('')
  const add = () => {
    const text = draft.trim()
    if (text && !items.includes(text)) onChange([...items, text])
    setDraft('')
  }
  return (
    <div className="pe-block">
      <h4>{title}</h4>
      <p className="muted">{hint}</p>
      <ul className="pe-lines">
        {items.map((it, i) => (
          <li key={i}>
            <textarea
              rows={Math.min(4, Math.max(1, Math.ceil(it.length / 70)))}
              value={it}
              aria-label={`${title} ${i + 1}`}
              onChange={(e) => onChange(items.map((x, j) => (j === i ? e.target.value : x)))}
            />
            <button className="pe-remove" title="Togli" onClick={() => onChange(items.filter((_, j) => j !== i))}>
              ✕
            </button>
          </li>
        ))}
      </ul>
      <div className="pe-add">
        <input
          value={draft}
          placeholder={placeholder}
          maxLength={500}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && add()}
        />
        <button className="action" onClick={add} disabled={!draft.trim()}>
          Aggiungi
        </button>
      </div>
    </div>
  )
}

export default function PersonalityEditor({
  character,
  onChange,
  onOpenMemories,
}: {
  character: Character
  onChange: (c: Character) => void
  onOpenMemories?: () => void
}) {
  const name = character.sheet.name
  const [p, setP] = useState<Personality>(() => fromCharacter(character))
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => setP(fromCharacter(character)), [character])

  const dirty = JSON.stringify(p) !== JSON.stringify(fromCharacter(character))
  const traitsOk = p.traits.length > 0 && p.traits.every((t) => t.name.trim() && t.how.trim())
  const names = p.traits.map((t) => t.name.trim().toLowerCase())
  const duplicate = new Set(names).size !== names.length

  const setTrait = (i: number, patch: Partial<Trait>) =>
    setP((x) => ({ ...x, traits: x.traits.map((t, j) => (j === i ? { ...t, ...patch } : t)) }))

  async function save() {
    setBusy(true)
    setStatus('')
    try {
      const updated = await api.setPersonality({
        ...p,
        flaws: p.flaws.filter((f) => f.name.trim()),
      })
      onChange(updated)
      setStatus(`Salvato (versione ${updated.version} della scheda). ${name} sarà così dal prossimo messaggio.`)
    } catch (e) {
      setStatus(e instanceof Error ? `Salvataggio non riuscito: ${e.message}` : 'Salvataggio non riuscito.')
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <div className="pe-closed">
        <button className="action primary" onClick={() => setOpen(true)}>
          ✎ Personalizza carattere, abitudini e ricordi di {name}
        </button>
      </div>
    )
  }

  return (
    <section className="pe">
      <h3>Personalizza {name} a mano</h3>
      <p className="muted">
        Scrivi come parleresti di una persona vera. Le intensità dei tratti si regolano con i cursori qui sopra dopo
        aver salvato. I ricordi su di te e sulla vostra storia invece stanno nella pagina{' '}
        {onOpenMemories ? (
          <button className="link" onClick={onOpenMemories}>
            Ricordi
          </button>
        ) : (
          'Ricordi'
        )}
        , dove puoi aggiungerli con «+ Aggiungi un ricordo».
      </p>

      <div className="pe-block">
        <h4>Tratti caratteriali</h4>
        <p className="muted">Nome del tratto, come si vede e in quali momenti viene fuori.</p>
        {p.traits.map((t, i) => (
          <div key={i} className="pe-trait">
            <div className="pe-trait-head">
              <input
                value={t.name}
                placeholder="es. romantica e nostalgica"
                maxLength={60}
                aria-label="Nome del tratto"
                onChange={(e) => setTrait(i, { name: e.target.value })}
              />
              <button
                className="pe-remove"
                title="Togli il tratto"
                disabled={p.traits.length === 1}
                onClick={() => setP((x) => ({ ...x, traits: x.traits.filter((_, j) => j !== i) }))}
              >
                ✕
              </button>
            </div>
            <textarea
              rows={2}
              value={t.how}
              placeholder="Come si manifesta: es. conserva i biglietti dei concerti e ti racconta la storia di ognuno"
              maxLength={400}
              aria-label="Come si manifesta"
              onChange={(e) => setTrait(i, { how: e.target.value })}
            />
            <input
              value={t.when}
              placeholder="Quando: es. la sera tardi, quando la chiacchierata si fa tranquilla"
              maxLength={200}
              aria-label="Quando"
              onChange={(e) => setTrait(i, { when: e.target.value })}
            />
          </div>
        ))}
        <button
          className="action"
          disabled={p.traits.length >= 30}
          onClick={() => setP((x) => ({ ...x, traits: [...x.traits, { name: '', how: '', when: '', level: 50 }] }))}
        >
          + Nuovo tratto
        </button>
      </div>

      <Lines
        title="Difetti"
        hint="Piccole imperfezioni che la rendono reale."
        placeholder="es. arriva sempre in ritardo"
        items={p.flaws.map((f) => f.name)}
        onChange={(v) =>
          setP((x) => ({
            ...x,
            // Stessa lunghezza = testo modificato: il livello resta quello della riga
            flaws: v.map((n, i) => ({
              name: n,
              level: (v.length === x.flaws.length ? x.flaws[i] : x.flaws.find((f) => f.name === n))?.level ?? 50,
            })),
          }))
        }
      />
      <Lines
        title="Abitudini e comportamenti"
        hint={`Cose che ${name} fa sempre, modi di scrivere, reazioni tipiche.`}
        placeholder="es. ti dà il buongiorno con un emoji di caffè"
        items={p.behaviors}
        onChange={(v) => setP((x) => ({ ...x, behaviors: v }))}
      />
      <Lines
        title={`Ricordi della vita di ${name}`}
        hint="Il suo passato: infanzia, famiglia, viaggi, amori, episodi. Li racconterà come ricordi veri."
        placeholder="es. a 12 anni ha vinto una gara di poesia a Bologna"
        items={p.backstory}
        onChange={(v) => setP((x) => ({ ...x, backstory: v }))}
      />

      {duplicate && <p className="muted">Due tratti hanno lo stesso nome: cambiane uno.</p>}
      <div className="actions">
        <button className="action primary" onClick={save} disabled={busy || !dirty || !traitsOk || duplicate}>
          {busy ? 'Salvo…' : 'Salva'}
        </button>
        <button
          className="action"
          onClick={() => {
            setP(fromCharacter(character))
            setOpen(false)
            setStatus('')
          }}
        >
          {dirty ? 'Annulla' : 'Chiudi'}
        </button>
      </div>
      {status && <p className="muted">{status}</p>}
    </section>
  )
}
