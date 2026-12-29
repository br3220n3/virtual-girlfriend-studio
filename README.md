# Virtual Girlfriend Studio

Personaggio AI originale e persistente, usabile da PC Windows e da Android come PWA.
Il personaggio (identità, ricordi, aspetto) vive nell'app; i modelli AI sono pezzi sostituibili.

- Analisi e architettura (Fase 1): [documento di progetto](https://claude.ai/artifact/CGYjWZYBPK862zYveaEhiA)
- Decisioni architetturali: [`docs/decisions/`](docs/decisions/)

## Stato

**Milestone 1 — "lo scheletro che respira"** (Fase 2). Funziona:

- login con utente e password (Argon2id, sessione in cookie HttpOnly lato server, limite ai tentativi);
- chat con risposte in streaming da un **provider finto** (costo zero, nessuna chiave API);
- conversazioni e messaggi salvati in PostgreSQL, ritrovati dopo un riavvio e da un altro dispositivo;
- nome del personaggio modificabile, con versioni della scheda;
- PWA installabile (manifest + service worker);
- test automatici sull'API.

**Fase 3 — personaggio**: scheda completa di Nora (biografia, carattere, voce, gusti, relazione, regole) in un file
YAML modificabile, prompt di sistema costruito dalla scheda, pagina Identità completa.

**Fase 4 — modello AI vero**: adapter unico per le API compatibili OpenAI (Groq, OpenRouter, Mistral, Ollama),
modello scelto dal `.env`, errori del provider spiegati in chat, controllo consumi con limiti giornalieri e mensili.

**Fase 5 — memoria**: Nora ricorda ciò che le racconti anche dopo settimane. I ricordi vengono estratti in
sottofondo ogni 6 messaggi, ritrovati per significato (pgvector + embedding locali gratuiti) e mostrati nella
pagina **Ricordi**, dove si cercano, modificano, archiviano, cancellano ed esportano. La memoria si può spegnere.

**Telefono**: Nora si apre anche da Android con le stesse chat, tramite Tailscale ([come si fa](#nora-sul-telefono)).

**Fase 8 — messaggi spontanei**: Nora ti scrive per prima (buongiorno, un pensiero di giorno, uno la sera, un
richiamo a cose di cui avete parlato) secondo regole tue, e il telefono riceve una notifica ([dettagli](#messaggi-spontanei)).

**Chiamate a voce**: tasto 📞 in chat, parli e Nora ti risponde a voce ([dettagli](#chiamate-a-voce)).

Non ancora: deploy su server (Fase 7).

## Struttura

```
apps/
  api/                 FastAPI (Python 3.13, uv)
    app/
      core/            config, database, sicurezza
      auth/            login, sessioni, comando per creare utenti
      character/       Modulo A: scheda del personaggio e prompt di sistema
      conversation/    Modulo B: conversazioni, messaggi, streaming
      providers/       interfacce dei provider AI + provider finto
      memory/ images/ notifications/   moduli delle fasi successive (vuoti)
    migrations/        Alembic
    providers.yaml     modelli disponibili e loro limiti di contenuto
    tests/
  web/                 PWA React + Vite + TypeScript
compose.yaml           ambiente di sviluppo completo (Docker Compose)
docs/decisions/        perché abbiamo scelto cosa
```

## Avvio su Windows

### 1. Prerequisiti (una volta sola)

Servono solo Git e Docker Desktop. Da PowerShell:

```powershell
winget install --id Git.Git -e
winget install --id Docker.DockerDesktop -e
```

Riavvia il PC se Docker Desktop lo chiede, aprilo e attendi che dica "Engine running".
Facoltativi, per lavorare sul codice: `winget install --id Microsoft.VisualStudioCode -e`.

### 2. Scarica il progetto

```powershell
mkdir C:\Progetti -Force
cd C:\Progetti
git clone https://github.com/br3220n3/virtual-girlfriend-studio.git
cd virtual-girlfriend-studio
Copy-Item .env.example .env
```

### 3. Avvia tutto

```powershell
docker compose up --build
```

La prima volta scarica le immagini e installa le dipendenze: qualche minuto.
È pronto quando nel log compaiono `Application startup complete` (api) e `Local: http://localhost:5173/` (web).
Lascia questa finestra aperta; per fermare tutto premi `Ctrl+C`.

### 4. Crea il tuo utente

In una **seconda** finestra PowerShell, nella cartella del progetto:

```powershell
docker compose exec api python -m app.auth.cli create-user andrea "Andrea"
```

Ti chiede la password due volte (almeno 10 caratteri, non viene mostrata).

Password dimenticata? Questo la cambia e chiude le sessioni aperte; chat e ricordi restano:

```powershell
docker compose exec api python -m app.auth.cli set-password andrea
```

### 5. Prova

Apri <http://localhost:5173>, entra, scrivi un messaggio. La risposta arriva parola per parola.

## Verifica del milestone 1

| # | Verifica | Come |
|---|---|---|
| 1 | L'API è viva | <http://localhost:5173/api/health> risponde `{"status":"ok","database":"ok"}` |
| 2 | Login corretto e sbagliato | Password sbagliata: "Credenziali non valide". Giusta: entri |
| 3 | Chat in streaming | Il testo compare un po' alla volta |
| 4 | Persistenza | `Ctrl+C`, poi di nuovo `docker compose up`: i messaggi ci sono ancora |
| 5 | Nome modificabile | Identità → cambia nome → Salva: cambia nella sidebar e resta dopo il riavvio |
| 6 | Test automatici | `docker compose exec -e VGS_TEST_ADMIN_URL=postgresql://vgs:vgs@db:5432/vgs api pytest -q` → tutti `passed` |
| 7 | Installazione su Android | Vedi sotto |

Documentazione interattiva dell'API: <http://localhost:5173/api/docs>.

### Porte già occupate

Se all'avvio compare `port is already allocated`, un altro programma usa quella porta.
Apri il file `.env` e cambia `VGS_WEB_PORT`, `VGS_API_PORT` o `VGS_DB_PORT`, poi rilancia `docker compose up`.
Per vedere chi occupa una porta: `Get-NetTCPConnection -LocalPort 8000 | Select-Object OwningProcess` e poi
`Get-Process -Id <numero>`. Se cambi `VGS_WEB_PORT`, l'indirizzo dell'app diventa `http://localhost:<porta>`.

## Nora sul telefono

Il telefono apre la stessa Nora che gira sul PC, con le stesse chat, tramite [Tailscale](https://tailscale.com)
(piano gratuito): un indirizzo HTTPS fisso, nessuna porta aperta sul router. Il PC deve essere acceso, non in
sospensione, e connesso a Internet. Scelte e sicurezza: [docs/decisions/0006-telefono.md](docs/decisions/0006-telefono.md).

1. Crea un account gratuito su <https://login.tailscale.com>. Nella pagina **DNS** attiva **MagicDNS** e **HTTPS Certificates**.
2. Nel file `.env` aggiungi `COMPOSE_PROFILES=tunnel`, poi fai doppio clic su **Aggiorna Nora**.
3. Collega il PC al tuo account: apri il link `https://login.tailscale.com/a/...` che compare con
   ```powershell
   docker compose logs tunnel
   ```
   Poi, nella pagina **Machines**, menu ⋯ di `studio` → **Disable key expiry**, altrimenti il collegamento scade.
4. Rilancia **Aggiorna Nora**: alla fine scrive l'indirizzo completo, `https://studio.<rete>.ts.net`.
5. Sul telefono installa **Tailscale** dal Play Store ed entra con lo stesso account. Apri l'indirizzo con Chrome,
   fai il login, poi menu ⋮ → **Installa app**.

**Privato o pubblico.** Di norma (`VGS_TUNNEL_MODE=privato`) l'indirizzo si apre solo dai tuoi dispositivi con Tailscale
acceso. Con `VGS_TUNNEL_MODE=pubblico` (Tailscale Funnel) si apre da qualunque browser senza app, ma la pagina di login
è raggiungibile da tutta Internet.

**Spegnerlo.** Togli `COMPOSE_PROFILES=tunnel` dal `.env`, poi `docker compose rm -sf tunnel web-public`.

## Modificare il personaggio

La scheda di Nora (biografia, carattere, voce, gusti, regole) sta in
[`apps/api/characters/nora.yaml`](apps/api/characters/nora.yaml). Per cambiarla:

1. Modifica il file con VS Code (attenzione all'indentazione: è YAML).
2. Importala come nuova versione:
   ```powershell
   docker compose exec api python -m app.character.cli import characters/nora.yaml
   ```
3. Ricarica l'app. Chat e ricordi restano intatti; le versioni precedenti restano nello storico del database.

Il nome si cambia anche dalla pagina Identità. Per vedere il prompt di sistema che riceve il modello:
<http://localhost:5173/api/character/prompt> (da loggato).

## Collegare un modello AI vero

Il modello attivo si sceglie con `VGS_CHAT_MODEL` nel file `.env`; l'elenco è in
[`apps/api/providers.yaml`](apps/api/providers.yaml). Consigliato per partire a costo zero: **Groq, piano gratuito**.

1. Crea un account su <https://console.groq.com> (non serve la carta) e apri **API Keys** → **Create API Key**.
   Copia la chiave: viene mostrata una volta sola.
2. Nel file `.env` imposta:
   ```
   VGS_CHAT_MODEL=groq-gpt-oss
   VGS_GROQ_API_KEY=la-tua-chiave
   ```
3. Ricrea il container dell'API (un semplice restart non rilegge il `.env`):
   ```powershell
   docker compose up -d
   ```
4. Scrivi a Nora. In **Impostazioni** vedi il modello attivo, i messaggi di oggi e la spesa stimata.

Alternative: `openrouter-free` (gratis, circa 50 richieste al giorno, il modello sottostante può cambiare),
`mistral-large` (a pagamento, credito prepagato), `ollama-local` (gratis sul tuo PC, serve una GPU).
Per tornare al provider finto: `VGS_CHAT_MODEL=mock`.

**Controllo consumi** (nel `.env`, 0 = nessun limite): `VGS_DAILY_MESSAGE_LIMIT`, `VGS_DAILY_BUDGET_USD`,
`VGS_MONTHLY_BUDGET_USD`. Raggiunto un limite, Nora non chiama il modello e lo dice in chat.
Il costo è stimato con i prezzi di `providers.yaml`: per i modelli gratuiti resta 0.

**Privacy**: con un modello esterno, la scheda del personaggio e gli ultimi messaggi vengono inviati al provider.
Con i modelli gratuiti alcuni provider possono conservare o usare i dati: leggi i loro termini.

## Memoria

Dettagli e scelte in [docs/decisions/0005-memoria.md](docs/decisions/0005-memoria.md).

- **Embedding locali**: al primo avvio l'API scarica il modello multilingue (~220 MB, una volta sola, nel volume
  Docker `models`). Finché non è pronto la chat funziona lo stesso, con i soli ricordi importanti.
  Nei log: `docker compose logs api` mostra "Memoria pronta" quando è caricato.
- **Quando si aggiornano i ricordi**: ogni `VGS_MEMORY_EXTRACT_EVERY` messaggi tuoi (default 6), quando apri una
  nuova conversazione, oppure subito con il pulsante **Aggiorna adesso** nella pagina Ricordi.
  Ogni aggiornamento è una chiamata in più al modello della chat (o a quello di `VGS_MEMORY_MODEL`).
- **Cosa entra nel prompt**: i ricordi importanti (importanza 4-5) sempre, più i 6 più pertinenti al messaggio.
- **Archiviati**: restano visibili ma Nora non li usa più. I ricordi "temporanei" scadono da soli.
- **Memoria spenta**: niente estrazione né ricordi nel prompt. Riaccendendola, i messaggi scritti nel frattempo
  non vengono letti.
- **Privacy**: la ricerca avviene tutta sul tuo PC. Al provider del modello arrivano i messaggi da elaborare e i
  ricordi pertinenti, come già succede per la chat.

## Messaggi spontanei

Si regolano in **Impostazioni → Messaggi spontanei**: interruttore generale, quanti al giorno (1-5), giorni, fascia
oraria, pausa (es. ore di lavoro), tipi di messaggio, modalità silenziosa (notifica senza suono).

- **Chi li manda**: uno scheduler dentro l'API controlla ogni minuto (`VGS_SPONTANEOUS_CHECK_SECONDS`). Il PC deve
  essere acceso e Nora avviata: se all'ora prevista era spento, quel messaggio salta (niente "buongiorno" alle 15).
- **Quando**: la fascia (meno la pausa) è divisa in tanti blocchi quanti i messaggi al giorno, un messaggio per
  blocco a un minuto casuale, almeno 2 ore tra uno e l'altro. Niente messaggi se hai scritto negli ultimi 45 minuti,
  e dopo 2 messaggi spontanei senza risposta si ferma finché non scrivi tu.
- **Cosa scrive**: li genera il modello della chat con scheda, ricordi e ultimi messaggi; vede i suoi messaggi
  spontanei recenti per non ripetersi. In chat e nella notifica sono etichettati "messaggio programmato".
  Ognuno è una chiamata al modello e conta nel limite giornaliero dei messaggi.
- **Notifiche**: Web Push standard (VAPID, gratis). Si attivano dal telefono, dall'app aperta con l'indirizzo
  Tailscale: Impostazioni → Messaggi spontanei → **Attiva le notifiche**. Funziona anche con Tailscale privato: è il
  PC a consegnare la notifica al servizio push di Chrome (Google FCM), cifrata, e il telefono la riceve anche ad app
  chiusa. Per aprire la chat toccando la notifica, Tailscale sul telefono deve essere acceso.
  Le chiavi VAPID le crea l'API la prima volta e le salva nel database.
- **Xiaomi/MIUI**: se le notifiche arrivano in ritardo o non arrivano, in Impostazioni del telefono → App → Chrome:
  Risparmio batteria "Nessuna restrizione" e Avvio automatico attivo.
- **Sul PC** (http://localhost:5173, versione di sviluppo) il service worker è spento: le notifiche lì non si
  attivano, ma i messaggi arrivano comunque in chat.

## Aggiornare (un clic)

Quando su GitHub c'è una novità, non serve più lanciare comandi a mano.

**Una volta sola**, dalla cartella del progetto:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\installa-aggiornamenti.ps1
```

Crea sul desktop il collegamento **Aggiorna Nora**. Doppio clic e lui: avvia Docker Desktop se è spento,
scarica le novità (`git pull`, senza mai toccare file che hai modificato a mano), ricostruisce i container,
aspetta che tutto risponda e apre il browser. Se qualcosa va storto la finestra resta aperta con l'errore;
il registro completo è in `logs\aggiorna.log`.

**Aggiornamento automatico (facoltativo).** Con `-Automatico` crea anche un'Operazione pianificata di Windows
che ogni 30 minuti controlla GitHub e aggiorna da sola solo se c'è qualcosa di nuovo (gira col tuo utente,
quando sei collegato; `-OgniMinuti 60` per cambiare frequenza):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\installa-aggiornamenti.ps1 -Automatico
```

Per togliere collegamento e operazione: stesso comando con `-Rimuovi`.

**La pagina si aggiorna da sola.** In sviluppo il service worker della PWA è spento (quelli vecchi vengono
rimossi automaticamente al primo caricamento), quindi niente più `Ctrl+Shift+R`: dopo l'aggiornamento la scheda
aperta si ricarica con la versione nuova. Per provare la PWA offline in sviluppo metti `VGS_PWA_DEV=true` nel `.env`.
Nella versione di produzione la PWA installata controlla le novità ogni 30 minuti e quando torni sull'app,
e si aggiorna senza chiedere niente.

## Comandi utili

```powershell
# Ferma e cancella anche il database di sviluppo (riparti da zero)
docker compose down -v

# Log di un servizio
docker compose logs -f api

# Console del database
docker compose exec db psql -U vgs
```

## Costi

Milestone 1: zero. Nessun servizio a pagamento, nessuna chiave API.
Fase 5 (memoria): zero. Embedding calcolati in locale; l'estrazione usa il modello della chat (una chiamata
ogni 6 messaggi, conteggiata nei limiti di spesa).
Fase 4: zero con Groq (piano gratuito), OpenRouter free o Ollama locale; i limiti del `.env` proteggono dai costi
se passi a un modello a pagamento.
La stima completa (server, LLM, immagini) è nel documento di progetto.

## Chiamate a voce

In chat premi 📞 e parla: quando fai una pausa Nora risponde. Per interromperla parlale sopra o tocca la foto.
Botta e risposta finiscono in chat come messaggi normali, quindi anche nei ricordi. Gli audio non vengono salvati.

- **Ti ascolta** Groq (Whisper), con la stessa `VGS_GROQ_API_KEY` della chat: l'audio di quello che dici va a Groq.
- **Parla** con Aida di ElevenLabs se nel `.env` c'è `VGS_ELEVENLABS_API_KEY`. Il testo delle risposte va a ElevenLabs
  e consuma circa mezzo credito a carattere. Creando la chiave dalle solo il permesso Text to Speech e un limite di crediti.
- **Senza chiave o senza crediti** usa una voce gratuita che gira sul PC (Supertonic). Al primo avvio scarica circa
  400 MB: finché non ha finito la voce può non partire.

Il microfono funziona da `http://localhost` e dall'indirizzo `https` del telefono. Con le cuffie l'eco sparisce del tutto.
Perché queste scelte: [`docs/decisions/0008-voce.md`](docs/decisions/0008-voce.md).
