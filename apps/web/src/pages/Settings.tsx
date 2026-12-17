import { useEffect, useState } from 'react'
import { api, type Usage } from '../api'

function limit(value: number, max: number, unit = '') {
  return max ? `${value}${unit} di ${max}${unit}` : `${value}${unit} (nessun limite)`
}

export default function Settings({ onLogout }: { onLogout: () => void }) {
  const [usage, setUsage] = useState<Usage | null>(null)

  useEffect(() => {
    api.usage().then(setUsage).catch(() => setUsage(null))
  }, [])

  const isMock = usage?.model.id === 'mock'
  const money = (n: number) => n.toFixed(4)

  return (
    <section className="content">
      <div className="welcome">
        <h1>Impostazioni</h1>
        <p>Il modello si sceglie nel file .env (VGS_CHAT_MODEL). Memoria e messaggi spontanei arriveranno nelle prossime fasi.</p>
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
      <div className="field">
        <span>Messaggi spontanei</span>
        <select disabled>
          <option>Disattivati (Fase 8)</option>
        </select>
      </div>
      <div className="field">
        <span>Memoria</span>
        <select disabled>
          <option>Non ancora attiva (Fase 5)</option>
        </select>
      </div>
      <div className="actions">
        <button className="action" onClick={onLogout}>
          Esci
        </button>
      </div>
      <div className="disclaimer">
        {isMock
          ? 'Le conversazioni sono salvate sul tuo database. Con il provider di prova nessun dato esce dal tuo PC.'
          : 'Le conversazioni sono salvate sul tuo database. I messaggi recenti e la scheda del personaggio vengono inviati al provider del modello attivo per generare la risposta.'}
      </div>
    </section>
  )
}
