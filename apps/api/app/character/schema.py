"""Scheda del personaggio: la fonte di verità dell'identità, indipendente dal modello AI.

La scheda predefinita sta in characters/nora.yaml; nel database ogni modifica è una nuova versione.
"""
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator

from app.character.look import Look

# Intensità di tratti, gusti e difetti: 1 = appena accennato, 100 = dominante.
Level = Field(default=50, ge=1, le=100)

DEFAULT_SHEET_FILE = Path(__file__).resolve().parents[2] / "characters" / "nora.yaml"


class Appearance(BaseModel):
    hair: str
    eyes: str
    skin: str
    freckles: str
    face: str = ""
    style: str = ""


class VisualIdentity(BaseModel):
    """Come appare nelle immagini: il volto resta fisso, cambiano solo scena e vestiti."""

    # Descrizione fissa del volto, in inglese (i modelli d'immagine la capiscono meglio)
    prompt: str
    # Come sopra ma senza il volto, per le foto in cui il viso resta fuori
    body_prompt: str = ""
    # Foto di riferimento del volto scelto, relative alla cartella characters/ (max 4, sotto 512x512)
    reference_images: list[str] = Field(default=[], max_length=4)
    # Aggiunto a ogni immagine: tiene lo stile coerente
    style: str = ""


class Trait(BaseModel):
    name: str
    how: str
    when: str
    level: int = Level


class Flaw(BaseModel):
    name: str
    level: int = Level


class ToneExample(BaseModel):
    mood: str
    text: str


class Taste(BaseModel):
    area: str
    loves: str
    dislikes: str = ""
    level: int = Level


class CharacterSheet(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    narrative_age: int = Field(ge=21, le=80)  # sempre adulta
    appearance: Appearance
    visual_identity: VisualIdentity | None = None
    # Aspetto regolabile dal tab Aspetto (modellino 3D); None = mai toccato
    look: Look | None = None
    origins: str
    city: str
    job: str
    education: str = ""
    personal_project: str = ""
    core: str
    traits: list[Trait] = Field(min_length=1)
    flaws: list[Flaw] = []
    voice: list[str] = []
    tone_examples: list[ToneExample] = []
    tastes: list[Taste] = []
    favorite_topics: list[str] = []
    relationship: list[str] = []
    # Aggiunti a mano da Andrea (Identità → Personalizza): abitudini e modi di fare,
    # e ricordi della vita di lei (il suo passato, non quello che sa di lui: quello sta nei Ricordi)
    behaviors: list[str] = Field(default=[], max_length=40)
    backstory: list[str] = Field(default=[], max_length=60)
    rules: list[str] = Field(min_length=1)

    @field_validator("flaws", mode="before")
    @classmethod
    def _flaws_from_strings(cls, v):
        # Le schede salvate prima dei livelli avevano i difetti come semplici frasi
        return [{"name": f} if isinstance(f, str) else f for f in v or []]


def load_sheet_file(path: Path = DEFAULT_SHEET_FILE) -> CharacterSheet:
    return CharacterSheet.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
