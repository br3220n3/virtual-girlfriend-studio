# 0007 — Identità visiva di Nora: Master, volto C e 3D

Data: 2026-12-17 · Stato: in attesa di conferma di Andrea (sostituzione del volto C)

## Contesto

Andrea ha portato un "aggiornamento di continuità" (versione 1.1) preparato con un altro assistente: una scheda
grafica **Master**, una **Base identità** e un **Lookbook** di Nora, più l'esito di un esperimento 3D con fal.ai.
I file originali sono nella cartella condivisa del progetto (`nora-volto/master/`), non nel repo.

## Confronto con quello che c'è già

| Tema | Nel repo oggi | Nell'aggiornamento | Esito |
|---|---|---|---|
| Volto | candidato C (`characters/nora/volto.jpg`): trucco glam con eyeliner, zigomi alti, labbra piene lucide | Master: viso più naturale, poco trucco, lentiggini marcate su naso e guance, sorriso morbido | **Due volti diversi.** Va scelto un solo riferimento canonico |
| Capelli e occhi | rosso ramato lunghi e mossi, occhi verdi | uguale | compatibile |
| Altezza | ~170 cm (cursore Aspetto) | 176 cm | da aggiornare se si adotta il Master |
| Fisico | atletico tonico, vita stretta | atletico e formoso; target 106/64/96 cm, 62 kg | usare solo come descrittori generici ("athletic curvy figure, full bust, slim waist") |
| Interessi | musica, cinema, fotografia, cucina, viaggi, libri | + fitness, serie TV, videogiochi | aggiunta compatibile |
| Stack web | React + Vite (decisione 0001, già costruito) | "Next.js" del vecchio MASTER | **resta Vite**: rifare l'app in Next.js non porta nulla a una PWA privata dietro Tailscale |

## Cautele sui riferimenti

- La scheda Master contiene due riquadri centrali (selfie in palestra rosa, spiaggia in bikini) con **capelli castani
  e un viso diverso** da Nora: non vanno usati come riferimento di identità. Le pose ricalcano il moodboard di foto
  reali; per regola del progetto, quelle foto restano solo spunti di composizione, mai input.
- La Master contiene anche immagini in lingerie/bikini: **non si manda mai la scheda intera ai provider**. Come
  riferimento si usa solo il ritaglio del viso (`master-viso.jpg`), e le foto restano vestite e non esplicite.
- Nessun segno evidente che il volto Master sia di una persona reale, ma non è verificabile al 100%: è un render AI.

## Stato

**Approvato da Andrea**
- Nome Nora, personalità, 26 anni, capelli rosso ramato lunghi e mossi, occhi verdi, pelle chiara con lentiggini.
- Master e Lookbook ("è perfetta") come resa desiderata: fotorealistica, non plastificata.
- Stack attuale (Vite, FastAPI, Postgres+pgvector, FLUX.2 su Cloudflare, Tailscale).

**Scartato**
- GLB di fal.ai Hyper3D Rodin v2.5 (~0,40 USD): occhi rigidi, pelle plastificata, capelli a scultura. Non riggarlo.
- Foto del volto proiettata sul modello MakeHuman (PR 14): deformata.
- Migrazione a Next.js.

**Da fare**
1. Conferma di Andrea: Master come volto canonico al posto del C.
2. Se sì: `master-viso.jpg` → `characters/nora/volto.jpg`, aggiornare `visual_identity` e `FACE_FIXED`, altezza
   176 cm (cursore ~70), interessi fitness/serie TV/videogiochi, poi qualche foto di prova per la coerenza.
3. Tavola tecnica neutra (fronte, tre quarti, profilo) del volto Master, utile sia alle foto sia a un futuro 3D.
4. 3D: in pausa finché Andrea non lo riprende (vedi sotto).

## Valutazione 3D (MetaHuman + Blender) — nessuna spesa

**Licenza.** Da MetaHuman 5.6 (giugno 2025) Creator è dentro Unreal Engine, gratuito, e la licenza permette di
usare i personaggi anche fuori da Unreal (altri motori, Blender). Per un uso personale non ci sono costi.

**Hardware.** Serve il PC di casa: Windows 64 bit, GPU dedicata recente (indicativamente RTX con almeno 8 GB di
VRAM), 32 GB di RAM consigliati e 100+ GB liberi per Unreal. Il PC dell'ufficio non è adatto. Le specifiche
esatte vanno controllate sulla pagina ufficiale della versione installata.

**Fedeltà al volto.** "Mesh to MetaHuman" parte da una mesh o da riprese, non da una singola immagine: con una sola
foto il risultato si avvicina ma va ritoccato a mano. Realistico arrivare a "somiglia", non a "è identica".

**Integrazione nella PWA, il punto critico.**
- Un MetaHuman completo non entra in un browser Android: capelli a ciocche (groom) non esportabili in glTF,
  rig facciale RigLogic proprietario, texture 4-8K, centinaia di migliaia di poligoni.
- Serve una versione ridotta fatta in Blender: LOD basso (30-60k triangoli), capelli a "card", texture 2K in KTX2,
  52 blendshape stile ARKit per espressioni e lip-sync. Fattibile, ma è lavoro manuale di diversi giorni, e la
  resa scende parecchio rispetto ai render.
- Pixel streaming da Unreal: qualità piena, ma il PC deve restare acceso con la GPU impegnata e serve banda
  stabile sul telefono. Sconsigliato per un'app personale.

**Raccomandazione.** Il 3D realistico nel browser costa molto lavoro per una resa inferiore alle foto. Rende di più,
per lo stesso sforzo, un "ritratto animato": dal volto canonico, brevi clip in cui Nora parla o sorride, generate
on-demand (modelli open come LivePortrait sul PC di casa, o un servizio video a pagamento solo con ok esplicito).
Il modellino 3D attuale resta come anteprima stilizzata del tab Aspetto.

## Fonti

- Licenza MetaHuman: https://www.metahuman.com/license
- MetaHuman fuori da Unreal (giugno 2025): https://www.cgchannel.com/2025/06/you-can-now-sell-metahumans-or-use-them-in-unity-or-godot/
- Requisiti hardware: https://dev.epicgames.com/documentation/metahuman/metahuman-hardware-requirements-in-unreal-engine
