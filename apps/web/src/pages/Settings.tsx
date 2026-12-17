import { useEffect, useState } from 'react'
import { api, type Character, type Usage } from '../api'
import Appearance from './Appearance'
import Spontaneous from './Spontaneous'

function limit(value: number, max: number, unit = '') {
  return max ? `${value}${unit} di ${max}${unit}` : `${value}${unit} (nessun limite)`
}

type Tab = 'generale' | 'messaggi' | 'aspetto'

type Props = { character: Character; onCharacterChange: (c: Character) => void; onLogout: () => void }

export default function Settings({ character, onCharacterChange, onLogout }: Props) {
  const [tab, setTab] = useState<Tab>('generale')
  return (
    <section className="content">
      <div className="tabs" role="tablist">
        {(['generale', 'messaggi', 'aspetto'] as Tab[]).map((t) => (
          <button key={t} role="tab" aria-selected={t === tab} className={t === tab ? 'on' : ''} onClick={() => setTab(t)}>
            {{ generale: 'Generale', messaggi: 'Messaggi spontanei', aspetto: 'Aspetto' }[t]}
          </button>
        ))}
      </div>
      {tab === 'generale' && <General onLogout={onLogout} />}
      {tab === 'messaggi' && <Spontaneous name={character.sheet.name} />}
      {tab === 'aspetto' && <Appearance character={character} onChange={onCharacterChange} />}
    </section>
  )
}

function General({ onLogout }: { onLogout: () => void }) {
  const [usage, setUsage] = useState<Usage | null>(null)

  useEffect(() => {
    api.usage().then(setUsage).catch(() => setUsage(null))
  }, [])

  const isMock = usage?.model.id === 'mock'
  const money = (n: number) => n.toFixed(4)

  return (
    <>
      <div className="welcome">
        <h1>Impostazioni</h1>
        <p>Il modello si sceglie nel file .env (VGS_CHAT_MODEL). La memoria si gestisce nella pagina Ricordi, i messaggi spontanei nella scheda qui sopra.</p>
      </div>
      <div className="field">
        <span>Modello AI attivo</span>
        <input readOnly value={usage ? `${usage.model.id} (${usage.model.name})${usage.model.free ? ' · gratuito' : ''}` : '…'} />
      </div>
      {usage && (
        <>
          <div className="field">
            <span>Messaggi oggi</span>
            <input readOnly value={limit(usage.messages_today, usage.daily_message_limit)} />
          </div>
          <div className="field">
            <span>Spesa stimata (USD)</span>
            <input
              readOnly
              value={`oggi ${money(usage.cost_today_usd)} su ${usage.daily_budget_usd || '∞'} · mese ${money(usage.cost_month_usd)} su ${usage.monthly_budget_usd || '∞'}`}
            />
          </div>
        </>
      )}
      <div className="actions">
        <button className="action" onClick={onLogout}>
          Esci
        </button>
      </div>
      <div className="disclaimer">
        {isMock
          ? 'Le conversazioni sono salvate sul tuo database. Con il provider di prova nessun dato esce dal tuo PC.'
          : 'Le conversazioni sono salvate sul tuo database. I messaggi recenti, i ricordi pertinenti e la scheda del personaggio vengono inviati al provider del modello attivo per generare la risposta.'}
      </div>
    </>
  )
}
