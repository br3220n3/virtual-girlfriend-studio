# 0001 — Stack applicativo

Data: 2026-12-17 · Stato: approvata

## Decisione

- Frontend: **React + Vite + TypeScript**, PWA con `vite-plugin-pwa`. Sostituisce Next.js previsto nella bozza iniziale.
- Backend: **FastAPI** (Python 3.13), SQLAlchemy 2 asincrono con psycopg 3, Alembic, gestione ambiente con `uv`.
- Database: **PostgreSQL 17 + pgvector** (immagine `pgvector/pgvector:pg17`). pgvector verrà usato dalla Fase 5.
- Sviluppo con Docker Compose su Windows; produzione prevista su un VPS europeo con Caddy (Fase 7).

## Perché Vite e non Next.js

App privata per un solo utente: niente SEO né rendering lato server. Vite produce file statici serviti dallo
stesso dominio dell'API, quindi un processo in meno da gestire, niente CORS e cookie di sessione semplici.

## Conseguenze

Due linguaggi (TypeScript e Python). Accettato: il frontend resta sottile, la logica sta tutta nel backend.
