import { useEffect, useState } from 'react'
import { api, type GeneratedImage, type Shot } from '../api'

const IDEAS = [
  'selfie sulla sua terrazza a Lisbona al tramonto, maglione largo',
  'colazione in cucina, capelli raccolti male, tazza di caffè',
  'sul tram giallo, giacca di jeans, sorride alla fotocamera',
  'cena in trattoria, abito nero semplice, luce di candela',
]

type Orientation = 'portrait' | 'square' | 'landscape'

export default function Gallery() {
  const [images, setImages] = useState<GeneratedImage[]>([])
  const [scene, setScene] = useState('')
  const [orientation, setOrientation] = useState<Orientation>('portrait')
  const [shot, setShot] = useState<Shot>('selfie')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [hasFace, setHasFace] = useState(true)

  useEffect(() => {
    api.images().then(setImages).catch(() => setImages([]))
  }, [])

  async function create() {
    setBusy(true)
    setError('')
    try {
      const img = await api.createImage(scene.trim(), orientation, shot)
      setImages((list) => [img, ...list])
      setScene('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Errore')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="content">
      <div className="welcome">
        <h1>Galleria personale</h1>
        <p>Descrivi una scena: il volto di Nora resta sempre lo stesso, cambiano posto, luce e vestiti.</p>
      </div>

      <div className="card wide">
        {hasFace && (
          <div className="face-ref">
            <img src="/api/images/reference" alt="Volto di riferimento di Nora" onError={() => setHasFace(false)} />
            <p>Volto di riferimento: ogni foto parte da qui.</p>
          </div>
        )}
        <label className="field">
          <span>Scena</span>
          <textarea rows={2} value={scene} maxLength={600} onChange={(e) => setScene(e.target.value)}
            placeholder="Dove si trova, cosa fa, cosa indossa…" />
        </label>
        <div className="scene-chips">
          {IDEAS.map((i) => (
            <button key={i} type="button" onClick={() => setScene(i)}>{i}</button>
          ))}
        </div>
        <label className="field">
          <span>Tipo di foto</span>
          <select value={shot} onChange={(e) => setShot(e.target.value as Shot)}>
            <option value="selfie">Selfie col telefono</option>
            <option value="mirror">Selfie allo specchio</option>
            <option value="outfit">Outfit, senza viso</option>
            <option value="friend">Scattata da un'amica</option>
            <option value="pro">Da fotografo</option>
          </select>
        </label>
        <label className="field">
          <span>Formato</span>
          <select value={orientation} onChange={(e) => setOrientation(e.target.value as Orientation)}>
            <option value="portrait">Verticale</option>
            <option value="square">Quadrato</option>
            <option value="landscape">Orizzontale</option>
          </select>
        </label>
        {error && <div className="error">{error}</div>}
        <button className="action primary" onClick={create} disabled={busy || scene.trim().length < 3}>
          {busy ? 'Sto scattando… (fino a un minuto)' : 'Crea la foto'}
        </button>
      </div>

      {images.length === 0 ? (
        <p className="muted">Nessuna foto ancora.</p>
      ) : (
        <div className="gallery">
          {images.map((img) => (
            <a key={img.name} href={img.url} target="_blank" rel="noreferrer">
              <img src={img.url} alt={`Foto del ${new Date(img.created_at).toLocaleString('it-IT')}`} loading="lazy" />
            </a>
          ))}
        </div>
      )}
    </section>
  )
}
