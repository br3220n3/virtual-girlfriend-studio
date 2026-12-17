"""Crea un utente o cambia la password da riga di comando.

Uso (dentro il container api):
    python -m app.auth.cli create-user andrea "Andrea"
    python -m app.auth.cli set-password andrea
La password viene chiesta in modo nascosto.
"""
import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from app.auth.models import User
from app.auth.service import create_user, set_password
from app.core.db import SessionLocal


async def _create(username: str, display_name: str, password: str) -> None:
    async with SessionLocal() as db:
        if await db.scalar(select(User).where(User.username == username.lower())):
            sys.exit(f"L'utente '{username}' esiste già.")
        await create_user(db, username, display_name, password)
    print(f"Utente '{username}' creato.")


async def _set_password(username: str, password: str) -> None:
    async with SessionLocal() as db:
        if not await set_password(db, username, password):
            sys.exit(f"L'utente '{username}' non esiste.")
    print(f"Password di '{username}' cambiata. Rifai il login su tutti i dispositivi.")


def _ask_password() -> str:
    pw = getpass.getpass("Password nuova (non si vede mentre scrivi): ")
    if len(pw) < 10:
        sys.exit("La password deve avere almeno 10 caratteri.")
    if pw != getpass.getpass("Ripeti la password: "):
        sys.exit("Le password non coincidono.")
    return pw


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.auth.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-user", help="crea un nuovo utente")
    p.add_argument("username")
    p.add_argument("display_name", nargs="?", default=None)
    p = sub.add_parser("set-password", help="cambia la password e chiude tutte le sessioni aperte")
    p.add_argument("username")
    args = parser.parse_args()

    if args.cmd == "create-user":
        asyncio.run(_create(args.username, args.display_name or args.username, _ask_password()))
    elif args.cmd == "set-password":
        asyncio.run(_set_password(args.username, _ask_password()))


if __name__ == "__main__":
    main()
