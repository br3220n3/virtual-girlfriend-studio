"""Importa una scheda YAML come nuova versione del personaggio di un utente.

Uso (dentro il container api):
    python -m app.character.cli import characters/nora.yaml
    python -m app.character.cli import characters/nora.yaml --user andrea
Chat e ricordi non cambiano; la versione precedente resta nello storico.
Quello che hai aggiunto a mano dalla pagina Identità non si perde: abitudini e ricordi di lei restano
se il file non li ha, e i tratti/difetti con un nome che il file non conosce vengono aggiunti in coda.
"""
import argparse
import asyncio
import sys
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select

from app.auth.models import User
from app.character.schema import CharacterSheet, load_sheet_file
from app.character.service import get_or_create_character, save_new_version
from app.core.db import SessionLocal


async def _import(path: Path, username: str | None) -> None:
    try:
        sheet = load_sheet_file(path)
    except (ValidationError, OSError) as exc:
        sys.exit(f"Scheda non valida: {exc}")
    async with SessionLocal() as db:
        query = select(User).order_by(User.created_at)
        if username:
            query = query.where(User.username == username.lower())
        user = await db.scalar(query)
        if user is None:
            sys.exit("Utente non trovato.")
        char, current = await get_or_create_character(db, user)
        kept = keep_manual_additions(sheet, current)
        version = await save_new_version(db, char, sheet, f"importata da {path.name}")
    print(f"Scheda di {sheet.name} importata per '{user.username}': versione {version}.")
    if kept:
        print("Mantenuto dalla scheda precedente (aggiunto a mano): " + ", ".join(kept) + ".")


def keep_manual_additions(new: CharacterSheet, current: CharacterSheet) -> list[str]:
    """Riporta nella scheda importata le aggiunte fatte a mano che il file non contiene."""
    kept: list[str] = []
    for field in ("behaviors", "backstory"):
        if field not in new.model_fields_set and getattr(current, field):
            setattr(new, field, list(getattr(current, field)))
            kept.append(f"{len(getattr(current, field))} {'abitudini' if field == 'behaviors' else 'ricordi di lei'}")
    for field, label in (("traits", "tratto"), ("flaws", "difetto")):
        names = {i.name.lower() for i in getattr(new, field)}
        for item in getattr(current, field):
            if item.name.lower() not in names:
                getattr(new, field).append(item)
                kept.append(f"{label} '{item.name}'")
    return kept


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.character.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("import", help="importa una scheda YAML come nuova versione")
    p.add_argument("file", type=Path)
    p.add_argument("--user", default=None, help="utente (predefinito: il primo creato)")
    args = parser.parse_args()
    if args.cmd == "import":
        asyncio.run(_import(args.file, args.user))


if __name__ == "__main__":
    main()
