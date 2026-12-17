# 0005 — Memory Engine

Data: 2026-12-17 · Stato: proposta (PR Fase 5)

## Contesto

La spec (Modulo C) chiede ricordi persistenti per giorni e mesi, divisi per tipo, con ricerca semantica,
gestione delle contraddizioni, pagina per vederli e modificarli, e un interruttore. Vincolo: costo zero e
pochissime chiamate in più al modello (il piano gratuito di Groq ha limiti al minuto e al giorno).

## Decisione

- **Dove**: tabella `memories` in Postgres con colonna `vector` di pgvector (già nell'immagine del database).
  Nessun database vettoriale separato. La colonna non ha dimensione fissa: si può cambiare modello di embedding
  e all'avvio l'API ricalcola i vettori. Con i volumi di una persona (migliaia di ricordi) la scansione è
  istantanea; un indice HNSW si aggiunge solo se servirà.
- **Embedding**: interfaccia `EmbeddingProvider`; adapter `local` con fastembed (ONNX su CPU, niente PyTorch)
  e il modello `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dimensioni, ~220 MB,
  Apache 2.0, supporta l'italiano). Gratis e nessun dato esce dal PC. Adapter `hash` per test e prove offline.
- **Categorie**: fact, preference, episode, topic, temporary (con scadenza). L'identità del personaggio resta
  nella scheda; le conversazioni recenti arrivano già come cronologia. "Da non usare più" = stato `archived`.
- **Estrazione**: in sottofondo ogni N messaggi dell'utente (default 6), all'apertura di una nuova conversazione
  e su richiesta. Una sola chiamata al modello per lotto: riceve i messaggi nuovi e i 15 ricordi esistenti più
  vicini e risponde in JSON con azioni `add` / `update` / `archive`. Così le contraddizioni aggiornano o
  archiviano il ricordo vecchio invece di duplicarlo. Se la chiamata fallisce, i messaggi restano da elaborare.
- **Recupero**: a ogni messaggio, ricordi importanti (4-5) più i più pertinenti per significato (soglia di
  similarità configurabile) entrano in una sezione "Ricordi" del prompt, dopo la parte stabile della scheda.
- **Costi**: le estrazioni sono registrate in `memory_runs` e contano nei budget di spesa.
- **Controllo dell'utente**: pagina Ricordi (ricerca, modifica, importanza, archivia, cancella, aggiungi a mano,
  esporta JSON, cancella tutto), interruttore per utente.

## Alternative scartate

- Embedding via API (Mistral, OpenAI, Voyage): a pagamento o con limiti, e i testi uscirebbero dal PC.
- Salvare ogni messaggio come vettore: tanti duplicati, nessuna gestione delle contraddizioni.
- Estrazione a ogni messaggio: raddoppierebbe le chiamate e consumerebbe il piano gratuito.
- mem0 / LangChain memory: dipendenze pesanti per una logica che qui sta in un file.
