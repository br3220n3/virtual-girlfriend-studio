"""Crea un utente da riga di comando.

Uso (dentro il container api):
    python -m app.auth.cli create-user andrea "Andrea"
La password viene chiesta in modo nascosto.
"""
import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from app.auth.models import User
from app.auth.service import create_user
from app.core.db import SessionLocal


async def _create(username: str, display_name: str, password: str) -> None:
    async with SessionLocal() as db:
        if await db.scalar(select(User).where(User.username == username.lower())):
            sys.exit(f"L'utente '{username}' esiste già.")
        await create_user(db, username, display_name, password)
    print(f"Utente '{username}' creato.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.auth.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-user", help="crea un nuovo utente")
    p.add_argument("username")
    p.add_argument("display_name", nargs="?", default=None)
    args = parser.parse_args()

    if args.cmd == "create-user":
        pw = getpass.getpass("Password: ")
        if len(pw) < 10:
            sys.exit("La password deve avere almeno 10 caratteri.")
        if pw != getpass.getpass("Ripeti la password: "):
            sys.exit("Le password non coincidono.")
        asyncio.run(_create(args.username, args.display_name or args.username, pw))


if __name__ == "__main__":
    main()
