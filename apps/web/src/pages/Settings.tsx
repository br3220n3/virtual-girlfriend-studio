export default function Settings({ onLogout }: { onLogout: () => void }) {
  return (
    <section className="content">
      <div className="welcome">
        <h1>Impostazioni</h1>
        <p>Memoria, messaggi spontanei e provider AI si configureranno qui nelle prossime fasi.</p>
      </div>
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
        Le conversazioni sono salvate sul tuo database. Nessun dato viene inviato a servizi esterni con il provider di prova.
      </div>
    </section>
  )
}
