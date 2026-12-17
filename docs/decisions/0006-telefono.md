# 0006 — Nora sul telefono

Data: 2026-12-17 · Stato: proposta

## Contesto

Nora gira sul PC di Andrea. Dal telefono Android serve la stessa Nora, con le stesse chat, in HTTPS (obbligatorio per
installare la PWA), a costo zero e con un indirizzo che non cambia.

## Decisione

- **Tailscale in un container**, servizio `tunnel`, acceso solo con `COMPOSE_PROFILES=tunnel`. Modalità privata (Serve):
  l'indirizzo si apre solo dai dispositivi di Andrea. La modalità pubblica (Funnel) è un'opzione nel `.env`.
- **Versione compilata** per il telefono: servizio `web-public`, pagine statiche servite da Caddy, con service worker.
  Il server di sviluppo di Vite non esce dal PC.
- **Riavvio automatico** dei container (`unless-stopped`); con l'aggiornamento automatico attivo, Docker parte
  all'accesso a Windows.

## Scartati

- Tunnel temporaneo di Cloudflare: indirizzo diverso a ogni avvio, niente Server-Sent Events (la chat li usa).
- Tunnel Cloudflare con nome: richiede un dominio, e quello disponibile non va legato a Nora.
- ngrok gratuito: 1 GB al mese e una pagina di avviso prima dell'app.

## Sicurezza

- Caddy blocca dall'esterno la documentazione dell'API e lo stato del database; il resto chiede il login.
- Cookie di sessione `Secure` per chi arriva in HTTPS; in locale resta usabile `http://localhost`.
- Login: 5 errori per IP ogni 15 minuti (una linea IPv6 conta come un solo IP) e 50 in totale da qualunque IP.
- Risposte dell'API e foto mai in cache intermedie; intestazioni CSP, HSTS, anti-iframe e anti-indicizzazione.
- La porta 5173 ora risponde solo dal PC, non più dalla rete locale.
- Il nome del PC nell'indirizzo finisce nei registri pubblici dei certificati HTTPS: usarne uno neutro.

## Limiti

- Con il PC spento, in sospensione o senza rete, il telefono non raggiunge Nora.
- Il volume Docker `tailscale` contiene l'identità del PC nella rete: `docker compose down -v` la cancella.
