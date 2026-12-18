from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.service import current_user
from app.character.look import CATALOG, Look, apply_look, describe_changes
from app.character.prompt import build_system_prompt
from app.character.schema import CharacterSheet, Flaw, Trait
from app.character.service import get_or_create_character, save_new_version
from app.core.db import get_db
from app.providers.registry import get_chat_provider

router = APIRouter(prefix="/api/character", tags=["character"])


class CharacterOut(BaseModel):
    version: int
    sheet: CharacterSheet


class NameIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)


@router.get("", response_model=CharacterOut)
async def get_character(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    char, sheet = await get_or_create_character(db, user)
    return CharacterOut(version=char.active_version, sheet=sheet)


@router.put("", response_model=CharacterOut)
async def replace_sheet(sheet: CharacterSheet, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Sostituisce l'intera scheda creando una nuova versione."""
    char, _ = await get_or_create_character(db, user)
    await save_new_version(db, char, sheet, "scheda modificata dall'API")
    return CharacterOut(version=char.active_version, sheet=sheet)


@router.patch("/name", response_model=CharacterOut)
async def rename(body: NameIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    char, sheet = await get_or_create_character(db, user)
    new_name = body.name.strip()
    if new_name and new_name != sheet.name:
        sheet.name = new_name
        await save_new_version(db, char, sheet, f"nome cambiato in {new_name}")
    return CharacterOut(version=char.active_version, sheet=sheet)


class LevelsIn(BaseModel):
    """Intensità per nome: tratti per nome, gusti per area, difetti per nome."""

    traits: dict[str, int] = {}
    tastes: dict[str, int] = {}
    flaws: dict[str, int] = {}


@router.patch("/levels", response_model=CharacterOut)
async def set_levels(body: LevelsIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Aggiorna le intensità (1-100) di tratti, gusti e difetti in una nuova versione della scheda."""
    char, sheet = await get_or_create_character(db, user)
    groups = [(sheet.traits, "name", body.traits), (sheet.tastes, "area", body.tastes), (sheet.flaws, "name", body.flaws)]
    changed = []
    for items, key, wanted in groups:
        known = {getattr(i, key) for i in items}
        if unknown := set(wanted) - known:
            raise HTTPException(422, f"Voci sconosciute: {', '.join(sorted(unknown))}")
        if bad := [n for n, v in wanted.items() if not 1 <= v <= 100]:
            raise HTTPException(422, f"Livelli fuori scala (1-100): {', '.join(bad)}")
        for item in items:
            name = getattr(item, key)
            if name in wanted and wanted[name] != item.level:
                changed.append(f"{name} {item.level}→{wanted[name]}")
                item.level = wanted[name]
    if changed:
        await save_new_version(db, char, sheet, "livelli: " + ", ".join(changed))
    return CharacterOut(version=char.active_version, sheet=sheet)


def _clean_lines(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        text = " ".join(line.split())
        if text and text not in out:
            out.append(text)
    return out


class PersonalityIn(BaseModel):
    """Tratti, difetti, abitudini e ricordi di lei scritti a mano: sostituiscono le liste attuali."""

    traits: list[Trait] = Field(min_length=1, max_length=30)
    flaws: list[Flaw] = Field(default=[], max_length=30)
    behaviors: list[str] = Field(default=[], max_length=40)
    backstory: list[str] = Field(default=[], max_length=60)


@router.put("/personality", response_model=CharacterOut)
async def set_personality(body: PersonalityIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Salva in una nuova versione della scheda il carattere modificato a mano dalla pagina Identità."""
    char, sheet = await get_or_create_character(db, user)
    traits = []
    for t in body.traits:
        name, how, when = (" ".join(x.split()) for x in (t.name, t.how, t.when))
        if not name or not how:
            raise HTTPException(422, "Ogni tratto ha bisogno di un nome e di come si manifesta")
        traits.append(Trait(name=name[:60], how=how[:400], when=(when or "in generale")[:200], level=t.level))
    flaws = [Flaw(name=" ".join(f.name.split())[:200], level=f.level) for f in body.flaws if f.name.strip()]
    for label, names in (("tratti", [t.name for t in traits]), ("difetti", [f.name for f in flaws])):
        if len(set(n.lower() for n in names)) != len(names):
            raise HTTPException(422, f"Ci sono due {label} con lo stesso nome")
    behaviors = [b[:300] for b in _clean_lines(body.behaviors)]
    backstory = [b[:500] for b in _clean_lines(body.backstory)]
    if (traits, flaws, behaviors, backstory) != (sheet.traits, sheet.flaws, sheet.behaviors, sheet.backstory):
        sheet.traits, sheet.flaws, sheet.behaviors, sheet.backstory = traits, flaws, behaviors, backstory
        await save_new_version(db, char, sheet, "carattere modificato a mano")
    return CharacterOut(version=char.active_version, sheet=sheet)


class LookOut(BaseModel):
    look: Look
    catalog: dict[str, dict[str, dict]]


@router.get("/look", response_model=LookOut)
async def get_look(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Aspetto attuale (quello predefinito se mai modificato) e catalogo delle opzioni."""
    _, sheet = await get_or_create_character(db, user)
    return LookOut(look=sheet.look or Look(), catalog=CATALOG)


@router.put("/look", response_model=CharacterOut)
async def set_look(look: Look, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Salva l'aspetto e riscrive descrizione (chat) e prompt delle foto in una nuova versione della scheda."""
    if bad := look.unknown_options():
        raise HTTPException(422, f"Valori non previsti per: {', '.join(bad)}")
    char, sheet = await get_or_create_character(db, user)
    note = describe_changes(sheet.look or Look(), look)
    if note or sheet.look is None:
        sheet.appearance, sheet.visual_identity = apply_look(look, sheet.appearance, sheet.visual_identity)
        sheet.look = look
        await save_new_version(db, char, sheet, note or "aspetto salvato")
    return CharacterOut(version=char.active_version, sheet=sheet)


@router.get("/prompt")
async def preview_prompt(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Mostra il prompt di sistema che riceverebbe il modello attivo (utile per il debug)."""
    _, sheet = await get_or_create_character(db, user)
    info = get_chat_provider().info
    return {"model": info.id, "content_policy": info.content_policy, "prompt": build_system_prompt(sheet, info.content_policy, user.display_name)}
