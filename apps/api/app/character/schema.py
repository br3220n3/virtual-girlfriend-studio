"""Scheda del personaggio: la fonte di verità dell'identità, indipendente dal modello AI.

La scheda predefinita sta in characters/nora.yaml; nel database ogni modifica è una nuova versione.
"""
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

DEFAULT_SHEET_FILE = Path(__file__).resolve().parents[2] / "characters" / "nora.yaml"


class Appearance(BaseModel):
    hair: str
    eyes: str
    skin: str
    freckles: str
    face: str = ""
    style: str = ""


class Trait(BaseModel):
    name: str
    how: str
    when: str


class ToneExample(BaseModel):
    mood: str
    text: str


class Taste(BaseModel):
    area: str
    loves: str
    dislikes: str = ""


class CharacterSheet(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    narrative_age: int = Field(ge=21, le=80)  # sempre adulta
    appearance: Appearance
    origins: str
    city: str
    job: str
    education: str = ""
    personal_project: str = ""
    core: str
    traits: list[Trait] = Field(min_length=1)
    flaws: list[str] = []
    voice: list[str] = []
    tone_examples: list[ToneExample] = []
    tastes: list[Taste] = []
    favorite_topics: list[str] = []
    relationship: list[str] = []
    rules: list[str] = Field(min_length=1)


def load_sheet_file(path: Path = DEFAULT_SHEET_FILE) -> CharacterSheet:
    return CharacterSheet.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
