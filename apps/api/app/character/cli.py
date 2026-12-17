"""Importa una scheda YAML come nuova versione del personaggio di un utente.

Uso (dentro il container api):
    python -m app.character.cli import characters/nora.yaml
    python -m app.character.cli import characters/nora.yaml --user andrea
Chat e ricordi non cambiano; la versione precedente resta nello storico.
"""
import argparse
import asyncio
import sys
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select

from app.auth.models import User
from app.character.schema import load_sheet_file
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
        char, _ = await get_or_create_character(db, user)
        version = await save_new_version(db, char, sheet, f"importata da {path.name}")
    print(f"Scheda di {sheet.name} importata per '{user.username}': versione {version}.")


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
