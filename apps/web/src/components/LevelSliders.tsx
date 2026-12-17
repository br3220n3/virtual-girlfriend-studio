import { useEffect, useMemo, useState } from 'react'
import { api, type Character, type Levels } from '../api'

// Un colore per voce, così ogni barra si riconosce a colpo d'occhio.
const COLORS = ['#e88aa8', '#f0a35e', '#e6cf5c', '#7fcf8e', '#5cc4d6', '#8f9cf0', '#c48ef0', '#f07c7c', '#5ed6b0']

const BANDS: [number, string][] = [
  [20, 'appena accennato'],
  [40, 'lieve'],
  [60, 'moderato'],
  [80, 'marcato'],
  [100, 'dominante'],
]
const band = (v: number) => BANDS.find(([top]) => v <= top)![1]

type Group = { key: keyof Levels; title: string; hint: string; items: { name: string; level: number }[] }

function toLevels(c: Character): Levels {
  const s = c.sheet
  return {
    traits: Object.fromEntries(s.traits.map((t) => [t.name, t.level])),
    tastes: Object.fromEntries(s.tastes.map((t) => [t.area, t.level])),
    flaws: Object.fromEntries(s.flaws.map((f) => [f.name, f.level])),
  }
}

function Slider({ label, value, color, onChange }: { label: string; value: number; color: string; onChange: (v: number) => void }) {
  return (
    <label className="level" style={{ '--c': color, '--p': `${((value - 1) / 99) * 100}%` } as React.CSSProperties}>
      <span className="level-head">
        <span className="level-name">{label}</span>
        <span className="level-band">{band(value)}</span>
        <output className="level-value">{value}</output>
      </span>
      <input
        type="range"
        min={1}
        max={100}
        value={value}
        aria-label={label}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  )
}

export default function LevelSliders({ character, onChange }: { character: Character; onChange: (c: Character) => void }) {
  const saved = useMemo(() => toLevels(character), [character])
  const [levels, setLevels] = useState<Levels>(saved)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => setLevels(saved), [saved])

  const s = character.sheet
  const groups: Group[] = [
    { key: 'traits', title: 'Carattere', hint: 'Quanto ogni tratto si sente nei suoi messaggi.', items: s.traits.map((t) => ({ name: t.name, level: t.level })) },
    { key: 'tastes', title: 'Gusti e passioni', hint: 'Quanto spesso e con che entusiasmo ne parla.', items: s.tastes.map((t) => ({ name: t.area, level: t.level })) },
    { key: 'flaws', title: 'Difetti', hint: 'Quanto si notano.', items: s.flaws },
  ]
  const dirty = groups.some((g) => g.items.some((i) => levels[g.key][i.name] !== saved[g.key][i.name]))

  function set(key: keyof Levels, name: string, v: number) {
    setLevels((l) => ({ ...l, [key]: { ...l[key], [name]: v } }))
    setStatus('')
  }

  async function save() {
    setBusy(true)
    try {
      const updated = await api.setLevels(levels)
      onChange(updated)
      setStatus(`Salvato (versione ${updated.version} della scheda). ${s.name} risponderà così dal prossimo messaggio.`)
    } catch (e) {
      setStatus(e instanceof Error ? `Salvataggio non riuscito: ${e.message}` : 'Salvataggio non riuscito.')
    } finally {
      setBusy(false)
    }
  }

  let color = 0
  return (
    <div className="levels">
      {groups.map((g) =>
        g.items.length ? (
          <div className="card levels-group" key={g.key}>
            <h3>{g.title}</h3>
            <p>{g.hint}</p>
            {g.items.map((i) => (
              <Slider
                key={i.name}
                label={i.name}
                value={levels[g.key][i.name] ?? i.level}
                color={COLORS[color++ % COLORS.length]}
                onChange={(v) => set(g.key, i.name, v)}
              />
            ))}
          </div>
        ) : null,
      )}
      <div className="levels-bar">
        <button className="action primary" onClick={save} disabled={!dirty || busy}>
          {busy ? 'Salvo…' : 'Salva livelli'}
        </button>
        <button className="action" onClick={() => setLevels(saved)} disabled={!dirty || busy}>
          Annulla modifiche
        </button>
        {status ? <span className="muted">{status}</span> : dirty && <span className="muted">Modifiche non salvate</span>}
      </div>
      <p className="disclaimer">
        I livelli cambiano il tono di {s.name}, non i limiti del servizio: anche al massimo la seduzione resta allusiva e
        non esplicita.
      </p>
    </div>
  )
}
