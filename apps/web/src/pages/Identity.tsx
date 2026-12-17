import { useState } from 'react'
import { api, type Character } from '../api'

export default function Identity({ character, onChange }: { character: Character; onChange: (c: Character) => void }) {
  const s = character.sheet
  const [name, setName] = useState(s.name)
  const [saved, setSaved] = useState('')

  async function save() {
    const updated = await api.rename(name)
    onChange(updated)
    setSaved(`Salvato (versione ${updated.version} della scheda).`)
  }

  return (
    <section className="content">
      <div className="welcome">
        <h1>La mia identità</h1>
        <p>Personaggio fittizio adulto. La scheda completa si definisce nella Fase 3.</p>
      </div>
      <div className="cards">
        <div className="card">
          <h3>Aspetto</h3>
          <p>
            {s.narrative_age} anni · capelli {s.appearance.hair} · occhi {s.appearance.eyes} · lentiggini{' '}
            {s.appearance.freckles}
          </p>
        </div>
        <div className="card">
          <h3>Personalità</h3>
          <p>{s.traits.join(', ')}.</p>
        </div>
        <div className="card">
          <h3>Biografia</h3>
          <p>{s.biography}</p>
        </div>
        <div className="card">
          <h3>Interessi</h3>
          <p>{s.interests.join(', ')}.</p>
        </div>
      </div>
      <label className="field">
        <span>Nome del personaggio</span>
        <input value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
      </label>
      <button className="action primary" onClick={save} disabled={!name.trim() || name.trim() === s.name}>
        Salva nome
      </button>
      {saved && <p className="muted">{saved}</p>}
    </section>
  )
}
