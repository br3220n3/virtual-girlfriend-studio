import logging

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.character.models import Character, CharacterVersion
from app.character.schema import CharacterSheet, load_sheet_file

log = logging.getLogger(__name__)


async def get_or_create_character(db: AsyncSession, user: User) -> tuple[Character, CharacterSheet]:
    char = await db.scalar(select(Character).where(Character.owner_id == user.id))
    if char is None:
        char = Character(owner_id=user.id, active_version=1)
        db.add(char)
        await db.flush()
        db.add(CharacterVersion(character_id=char.id, version=1, data=load_sheet_file().model_dump(), note="scheda iniziale"))
        await db.commit()
    version = await db.scalar(
        select(CharacterVersion).where(
            CharacterVersion.character_id == char.id, CharacterVersion.version == char.active_version
        )
    )
    try:
        return char, CharacterSheet.model_validate(version.data)
    except ValidationError:
        # Scheda salvata con un formato precedente: la aggiorniamo alla scheda predefinita,
        # mantenendo il nome scelto. La versione vecchia resta nello storico.
        log.info("Scheda in formato vecchio, aggiorno alla versione predefinita")
        sheet = load_sheet_file()
        sheet.name = version.data.get("name") or sheet.name
        await save_new_version(db, char, sheet, "aggiornamento automatico al nuovo formato della scheda")
        return char, sheet


async def save_new_version(db: AsyncSession, char: Character, sheet: CharacterSheet, note: str) -> int:
    new_version = char.active_version + 1
    db.add(CharacterVersion(character_id=char.id, version=new_version, data=sheet.model_dump(), note=note[:300]))
    char.active_version = new_version
    await db.commit()
    return new_version
