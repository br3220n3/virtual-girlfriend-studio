# 0004 — Primo modello reale a costo zero

Data: 2026-12-17 · Stato: approvata

## Contesto

Priorità di Andrea: costi il più vicino possibile a zero, tono seducente ma non esplicito, provider sostituibile.
Verifica dei listini ufficiali il 17/12/2026:

- **Mistral** (raccomandato nella Fase 1): il piano Free di AI Studio non include più l'uso dell'API
  (le chiamate rispondono 402 finché non si caricano crediti prepagati). Resta l'opzione a pagamento.
- **Groq**: piano gratuito senza carta, con limiti per minuto e per giorno sufficienti per una persona.
  La policy vieta i contenuti sessuali illegali e gli usi dannosi; il tono "non esplicito" rientra nei termini.
- **OpenRouter**: router `openrouter/free` con soli modelli gratuiti, circa 50 richieste al giorno senza credito.
  Il modello sottostante cambia: classificato `romantic` per prudenza.
- **Anthropic e Google**: esclusi per questo uso, come da 0002.

## Decisione

- Un solo adapter `openai_compatible` (httpx, streaming SSE) copre tutti i provider sopra e Ollama locale.
- Default consigliato: `groq-gpt-oss` (openai/gpt-oss-120b su Groq, piano Free). `mock` resta il default del repo.
- Errori del provider tradotti in messaggi chiari in chat (chiave mancante o errata, credito, limite 429,
  modello inesistente, timeout); un tentativo in più sugli errori 5xx e di connessione.
- Controllo consumi calcolato sulle risposte salvate: limite di messaggi al giorno e budget giornaliero e
  mensile in USD, configurabili nel `.env`. Superato un limite il modello non viene chiamato (HTTP 429).
- I piani gratuiti cambiano spesso: prezzi e limiti in `providers.yaml` vanno ricontrollati periodicamente.
