import logging

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.character.models import Character, CharacterVersion
from app.character.schema import CharacterSheet, load_sheet_file

log = logging.getLogger(__name__)


def fill_missing_levels(data: dict) -> dict:
    """Le schede salvate prima dei livelli non li hanno: prendiamo quelli della scheda predefinita
    (stesso nome di tratto, area di gusto o difetto), altrimenti resta il valore di default."""
    default = load_sheet_file()
    defaults = {
        "traits": {t.name: t.level for t in default.traits},
        "tastes": {t.area: t.level for t in default.tastes},
        "flaws": {f.name: f.level for f in default.flaws},
    }
    key = {"traits": "name", "tastes": "area", "flaws": "name"}
    data = dict(data)
    for field, by_name in defaults.items():
        items = []
        for item in data.get(field) or []:
            if isinstance(item, str):
                item = {"name": item}
            if isinstance(item, dict) and "level" not in item and item.get(key[field]) in by_name:
                item = {**item, "level": by_name[item[key[field]]]}
            items.append(item)
        if field in data:
            data[field] = items
    return data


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
        return char, CharacterSheet.model_validate(fill_missing_levels(version.data))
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
