# 0003 — Scheda del personaggio in YAML, versionata nel database

Data: 2026-12-17 · Stato: approvata

## Decisione

- La scheda di Nora (approvata da Andrea il 2026-12-17) vive in `apps/api/characters/nora.yaml`, sotto Git.
- Nel database ogni modifica è una nuova riga di `character_versions`; la conversazione registra quale versione
  ha generato ogni risposta. Cambiare la scheda non tocca chat né ricordi.
- Si aggiorna con `python -m app.character.cli import`, con `PUT /api/character` o, per il solo nome, dalla pagina Identità.
- Una scheda salvata in un formato precedente viene aggiornata in automatico alla scheda predefinita, mantenendo il nome.
- Il prompt di sistema è generato dalla scheda (`app/character/prompt.py`): parte stabile in testa, regola di contenuto
  del modello attivo in coda. Un test verifica che le regole fisse ci siano sempre.

## Perché un file YAML

Si legge e si modifica senza strumenti, ha la cronologia di Git e si può confrontare tra versioni.
Un editor completo nella PWA si potrà aggiungere più avanti usando lo stesso endpoint.
