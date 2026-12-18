import { useState } from 'react'
import { api, type Character } from '../api'
import LevelSliders from '../components/LevelSliders'
import PersonalityEditor from '../components/PersonalityEditor'

export default function Identity({
  character,
  onChange,
  onOpenMemories,
}: {
  character: Character
  onChange: (c: Character) => void
  onOpenMemories?: () => void
}) {
  const s = character.sheet
  const a = s.appearance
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
        <h1>
          {s.name}, {s.narrative_age} anni
        </h1>
        <p>{s.core}</p>
      </div>

      <LevelSliders character={character} onChange={onChange} />
      <PersonalityEditor character={character} onChange={onChange} onOpenMemories={onOpenMemories} />

      <div className="cards">
        <div className="card">
          <h3>Chi è</h3>
          <p>{s.job}</p>
          <p>{s.city}</p>
          <p>{s.origins}</p>
        </div>
        <div className="card">
          <h3>Aspetto</h3>
          <p>
            Capelli {a.hair}; occhi {a.eyes}; carnagione {a.skin}; lentiggini {a.freckles}{a.face && `; ${a.face}`}.
          </p>
          {a.style && <p>{a.style}.</p>}
        </div>
        <div className="card wide">
          <h3>Carattere</h3>
          <ul>
            {s.traits.map((t) => (
              <li key={t.name}>
                <strong>{t.name}</strong>: {t.how}.
              </li>
            ))}
          </ul>
          {s.flaws.length > 0 && <p>Difetti: {s.flaws.map((f) => f.name).join('; ')}.</p>}
        </div>
        {s.behaviors?.length > 0 && (
          <div className="card wide">
            <h3>Abitudini e comportamenti</h3>
            <ul>
              {s.behaviors.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          </div>
        )}
        {s.backstory?.length > 0 && (
          <div className="card wide">
            <h3>Ricordi della sua vita</h3>
            <ul>
              {s.backstory.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          </div>
        )}
        <div className="card wide">
          <h3>Gusti</h3>
          <ul>
            {s.tastes.map((t) => (
              <li key={t.area}>
                <strong>{t.area}</strong>: {t.loves}
                {t.dislikes && <span className="muted"> · non sopporta {t.dislikes}</span>}
              </li>
            ))}
          </ul>
        </div>
        {s.personal_project && (
          <div className="card wide">
            <h3>Progetto personale</h3>
            <p>{s.personal_project}</p>
          </div>
        )}
      </div>

      <label className="field">
        <span>Nome del personaggio</span>
        <input value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
      </label>
      <button className="action primary" onClick={save} disabled={!name.trim() || name.trim() === s.name}>
        Salva nome
      </button>
      {saved && <p className="muted">{saved}</p>}
      <p className="disclaimer">
        Carattere, difetti, abitudini e ricordi di lei si modificano qui sopra con «Personalizza»; il resto della scheda nel file apps/api/characters/nora.yaml (vedi README). Ogni modifica crea una
        nuova versione: chat e ricordi restano intatti.
      </p>
    </section>
  )
}
