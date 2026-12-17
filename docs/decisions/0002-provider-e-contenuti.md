# 0002 — Provider AI intercambiabili e limiti di contenuto

Data: 2026-12-17 · Stato: approvata

## Decisione

- L'app parla con i modelli solo tramite interfacce proprie (`ChatProvider`, in seguito `EmbeddingProvider` e
  `ImageProvider`). I modelli sono elencati in `apps/api/providers.yaml`: cambiare modello è un cambio di configurazione.
- Ogni modello dichiara `content_policy` (`romantic`, `suggestive`), presa dai termini d'uso del provider.
  Il prompt di sistema si adatta al modello attivo.
- Nessun aggiramento dei filtri: se un provider rifiuta, l'app lo registra e risponde con garbo.
- Tono scelto per ora: **seducente ma non esplicito**. Un provider locale open-weights per contenuti espliciti
  è previsto come aggiunta futura, eseguito sull'hardware di Andrea, solo se e quando deciso.
- Niente LiteLLM o LangChain: un adapter HTTP proprio basta e riduce le dipendenze.
- Fino alla Fase 4 è attivo solo il provider finto `mock` (costo zero).
