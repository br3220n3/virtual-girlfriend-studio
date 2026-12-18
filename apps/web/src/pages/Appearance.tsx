import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { api, type Character, type Look, type LookCatalog } from '../api'
import type { Mode, View } from '../three/NoraViewer'

// three.js pesa: si scarica solo quando apri questo tab
const NoraViewer = lazy(() => import('../three/NoraViewer'))

// Uguale a Look() nel backend: l'aspetto del volto di riferimento
const ORIGINAL: Look = {
  hair_color: 'ramato',
  hair_length: 92,
  hair_wave: 60,
  bangs: false,
  eye_color: 'verde',
  skin_tone: 'chiara',
  freckles: 55,
  height: 70,
  build: 50,
  tone: 68,
  bust: 70,
  hips: 64,
  waist: 34,
  makeup: 'naturale',
  lip_color: 'nude',
  outfit: 'casual',
  outfit_color: 'crema',
}

const cm = (h: number) => Math.round(155 + ((h - 1) / 99) * 30)
const pick = (v: number, steps: [number, string][]) => steps.find(([top]) => v <= top)![1]

function Slider(props: { label: string; value: number; min?: number; color: string; band: string; onChange: (v: number) => void }) {
  const { label, value, min = 1, color, band, onChange } = props
  return (
    <label className="level" style={{ '--c': color, '--p': `${((value - min) / (100 - min)) * 100}%` } as React.CSSProperties}>
      <span className="level-head">
        <span className="level-name">{label}</span>
        <span className="level-band">{band}</span>
        <output className="level-value">{value}</output>
      </span>
      <input type="range" min={min} max={100} value={value} aria-label={label} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  )
}

function Swatches({ label, options, value, onChange }: { label: string; options: LookCatalog[string]; value: string; onChange: (v: string) => void }) {
  return (
    <div className="look-row">
      <span className="look-label">
        {label} <b>{options[value]?.it}</b>
      </span>
      <div className="swatches" role="radiogroup" aria-label={label}>
        {Object.entries(options).map(([key, o]) => (
          <button
            key={key}
            role="radio"
            aria-checked={key === value}
            title={o.it}
            className={key === value ? 'swatch on' : 'swatch'}
            style={{ background: o.hex }}
            onClick={() => onChange(key)}
          />
        ))}
      </div>
    </div>
  )
}

function Choice<T extends string>({ label, options, value, onChange }: { label: string; options: Record<string, { it: string }>; value: T; onChange: (v: T) => void }) {
  return (
    <div className="look-row">
      <span className="look-label">{label}</span>
      <div className="segmented">
        {Object.entries(options).map(([key, o]) => (
          <button key={key} className={key === value ? 'on' : ''} onClick={() => onChange(key as T)}>
            {o.it}
          </button>
        ))}
      </div>
    </div>
  )
}

export default function Appearance({ character, onChange }: { character: Character; onChange: (c: Character) => void }) {
  const [catalog, setCatalog] = useState<LookCatalog | null>(null)
  const [saved, setSaved] = useState<Look | null>(null)
  const [look, setLook] = useState<Look | null>(null)
  const [view, setView] = useState<View>('figura')
  // Quale Nora mostrare: la MetaHuman fatta in Unreal o il modellino che segue i cursori
  const [mode, setModeState] = useState<Mode>(() => (localStorage.getItem('vgs.look.mode') === 'cursori' ? 'cursori' : 'metahuman'))
  const setMode = (m: Mode) => {
    localStorage.setItem('vgs.look.mode', m)
    setModeState(m)
  }
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api
      .look()
      .then((r) => {
        setCatalog(r.catalog)
        // Un backend più vecchio può non avere i cursori nuovi: si completano coi valori predefiniti
        const full = { ...ORIGINAL, ...r.look }
        setSaved(full)
        setLook(full)
      })
      .catch(() => setStatus("Non riesco a leggere l'aspetto di Nora."))
  }, [character.version])

  const colors = useMemo(
    () =>
      catalog &&
      look && {
        hair: catalog.hair_color[look.hair_color].hex,
        eyes: catalog.eye_color[look.eye_color].hex,
        skin: catalog.skin_tone[look.skin_tone].hex,
        lips: catalog.lip_color[look.lip_color].hex,
        outfit: catalog.outfit_color[look.outfit_color].hex,
      },
    [catalog, look],
  )

  if (!catalog || !look || !saved || !colors) return <p className="muted">{status || 'Carico il modellino…'}</p>

  const set = <K extends keyof Look>(k: K, v: Look[K]) => {
    setLook({ ...look, [k]: v })
    setStatus('')
  }
  const dirty = JSON.stringify(look) !== JSON.stringify(saved)
  const isOriginal = JSON.stringify(look) === JSON.stringify(ORIGINAL)
  const name = character.sheet.name

  const save = async () => {
    setBusy(true)
    try {
      const c = await api.setLook(look)
      setSaved(look)
      onChange(c)
      setStatus(`Salvato. Da ora le foto e la descrizione di ${name} seguono questo aspetto.`)
    } catch (e) {
      setStatus(e instanceof Error ? e.message : 'Salvataggio non riuscito')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="look">
      <div className="look-stage">
        <Suspense fallback={<div className="nora3d" />}>
          <NoraViewer shape={look} colors={colors} view={view} mode={mode} />
        </Suspense>
        <div className="look-modes" role="radiogroup" aria-label="Modello">
          <button role="radio" aria-checked={mode === 'metahuman'} className={mode === 'metahuman' ? 'on' : ''} onClick={() => setMode('metahuman')}>
            MetaHuman
          </button>
          <button role="radio" aria-checked={mode === 'cursori'} className={mode === 'cursori' ? 'on' : ''} onClick={() => setMode('cursori')}>
            Coi cursori
          </button>
        </div>
        <div className="look-views">
          <button className={view === 'figura' ? 'on' : ''} onClick={() => setView('figura')}>
            Figura intera
          </button>
          <button className={view === 'viso' ? 'on' : ''} onClick={() => setView('viso')}>
            Viso
          </button>
        </div>
        <span className="look-hint">Trascina per girarla · rotella o due dita per lo zoom</span>
      </div>

      <div className="look-panel">
        {mode === 'metahuman' && (
          <p className="muted look-note">
            Questa è {name} creata con MetaHuman: è fissa, i cursori qui sotto non la deformano. Servono per la descrizione usata nelle foto e
            per il modellino "Coi cursori".
          </p>
        )}
        <section>
          <h3>Capelli</h3>
          <Swatches label="Colore" options={catalog.hair_color} value={look.hair_color} onChange={(v) => set('hair_color', v)} />
          <Slider
            label="Lunghezza"
            color="#f0a35e"
            value={look.hair_length}
            band={pick(look.hair_length, [[15, 'cortissimi'], [35, 'caschetto'], [55, 'alle spalle'], [78, 'lunghi'], [100, 'lunghissimi']])}
            onChange={(v) => set('hair_length', v)}
          />
          <Slider
            label="Piega"
            color="#e6cf5c"
            value={look.hair_wave}
            band={pick(look.hair_wave, [[25, 'lisci'], [50, 'leggermente mossi'], [78, 'mossi'], [100, 'ricci']])}
            onChange={(v) => set('hair_wave', v)}
          />
          <label className="toggle">
            <input type="checkbox" checked={look.bangs} onChange={(e) => set('bangs', e.target.checked)} />
            Frangia
          </label>
        </section>

        <section>
          <h3>Viso</h3>
          <Swatches label="Occhi" options={catalog.eye_color} value={look.eye_color} onChange={(v) => set('eye_color', v)} />
          <Swatches label="Carnagione" options={catalog.skin_tone} value={look.skin_tone} onChange={(v) => set('skin_tone', v)} />
          <Slider
            label="Lentiggini"
            color="#c48ef0"
            min={0}
            value={look.freckles}
            band={pick(look.freckles, [[5, 'nessuna'], [35, 'leggere'], [70, 'visibili'], [100, 'tantissime']])}
            onChange={(v) => set('freckles', v)}
          />
        </section>

        <section>
          <h3>Corpo</h3>
          <Slider label="Altezza" color="#5cc4d6" value={look.height} band={`${cm(look.height)} cm`} onChange={(v) => set('height', v)} />
          <Slider
            label="Corporatura"
            color="#7fcf8e"
            value={look.build}
            band={pick(look.build, [[20, 'minuta'], [45, 'snella'], [70, 'morbida'], [100, 'formosa']])}
            onChange={(v) => set('build', v)}
          />
          <Slider
            label="Tonicità"
            color="#5ed6b0"
            value={look.tone}
            band={pick(look.tone, [[30, 'morbida'], [60, 'in forma'], [85, 'atletica'], [100, 'muscolosa']])}
            onChange={(v) => set('tone', v)}
          />
          <Slider label="Seno" color="#e88aa8" value={look.bust} band={pick(look.bust, [[30, 'piccolo'], [65, 'medio'], [100, 'abbondante']])} onChange={(v) => set('bust', v)} />
          <Slider label="Fianchi" color="#f07c7c" value={look.hips} band={pick(look.hips, [[30, 'stretti'], [65, 'morbidi'], [100, 'larghi']])} onChange={(v) => set('hips', v)} />
          <Slider label="Vita" color="#8f9cf0" value={look.waist} band={pick(look.waist, [[30, 'molto stretta'], [55, 'stretta'], [100, 'morbida']])} onChange={(v) => set('waist', v)} />
        </section>

        <section>
          <h3>Stile</h3>
          <Choice label="Trucco" options={catalog.makeup} value={look.makeup} onChange={(v) => set('makeup', v)} />
          {look.makeup !== 'nessuno' && (
            <Swatches label="Rossetto" options={catalog.lip_color} value={look.lip_color} onChange={(v) => set('lip_color', v)} />
          )}
          <Choice label="Look preferito" options={catalog.outfit} value={look.outfit} onChange={(v) => set('outfit', v)} />
          <Swatches label="Colore" options={catalog.outfit_color} value={look.outfit_color} onChange={(v) => set('outfit_color', v)} />
        </section>

        <div className="levels-bar">
          <button className="action primary" disabled={!dirty || busy} onClick={save}>
            {busy ? 'Salvo…' : 'Salva aspetto'}
          </button>
          <button className="action" disabled={!dirty || busy} onClick={() => setLook(saved)}>
            Annulla
          </button>
          <button className="action" disabled={isOriginal || busy} onClick={() => setLook(ORIGINAL)}>
            Aspetto originale
          </button>
          {status && <span className="muted">{status}</span>}
        </div>
        <p className="muted look-note">
          Il modellino è realistico ma resta un personaggio 3D (corpo base MakeHuman, licenza CC0): serve a scegliere, non è identico al volto fotorealistico. Le foto continuano a partire dal
          volto di riferimento e usano la nuova descrizione; con colori molto diversi dall'originale (capelli neri, occhi azzurri)
          il risultato può non essere sempre fedele.
        </p>
      </div>
    </div>
  )
}
