import subprocess
import sys

from sqlalchemy import select, update

from app.character.models import Character, CharacterVersion
from app.character.prompt import POLICY_RULES, build_system_prompt
from app.character.schema import load_sheet_file
from app.core.db import SessionLocal
from tests.conftest import API_DIR


def test_default_sheet_is_valid_and_adult():
    sheet = load_sheet_file()
    assert sheet.name == "Nora"
    assert sheet.narrative_age >= 21
    assert len(sheet.traits) == 7


def test_prompt_always_contains_fixed_rules_and_policy_last():
    sheet = load_sheet_file()
    for policy, rule in POLICY_RULES.items():
        prompt = build_system_prompt(sheet, policy, "Andrea")
        for r in sheet.rules:
            assert r in prompt
        assert prompt.rstrip().splitlines()[-1].startswith(f"- {rule}")
        assert "Andrea" in prompt
    # Policy sconosciuta: si ricade su quella più prudente
    assert POLICY_RULES["romantic"] in build_system_prompt(sheet, "boh", "Andrea")


def test_prompt_follows_name_change():
    sheet = load_sheet_file()
    sheet.name = "Elena"
    assert build_system_prompt(sheet, "romantic", "Andrea").startswith("Sei Elena,")


async def test_new_user_gets_full_sheet(logged):
    sheet = (await logged.get("/api/character")).json()["sheet"]
    assert sheet["city"].startswith("Lisbona")
    assert {t["name"] for t in sheet["traits"]} >= {"ironica e spiritosa", "sensuale e seducente"}


async def test_prompt_preview_endpoint(logged):
    r = (await logged.get("/api/character/prompt")).json()
    assert r["model"] == "mock"
    assert "## Regole" in r["prompt"]


async def test_put_replaces_sheet_as_new_version(logged):
    current = (await logged.get("/api/character")).json()
    sheet = current["sheet"]
    sheet["favorite_topics"] = ["un argomento nuovo"]
    r = await logged.put("/api/character", json=sheet)
    assert r.status_code == 200
    assert r.json()["version"] == current["version"] + 1
    # Una scheda non valida viene rifiutata
    sheet["narrative_age"] = 17
    assert (await logged.put("/api/character", json=sheet)).status_code == 422


async def test_legacy_sheet_is_upgraded_keeping_name(logged, user):
    await logged.get("/api/character")
    async with SessionLocal() as db:
        char = await db.scalar(select(Character).where(Character.owner_id == user.id))
        await db.execute(
            update(CharacterVersion)
            .where(CharacterVersion.character_id == char.id, CharacterVersion.version == char.active_version)
            .values(data={"name": "Vecchia", "traits": ["dolce"], "biography": "formato milestone 1"})
        )
        await db.commit()
        old_version = char.active_version
    r = (await logged.get("/api/character")).json()
    assert r["sheet"]["name"] == "Vecchia"
    assert r["sheet"]["city"].startswith("Lisbona")
    assert r["version"] == old_version + 1


async def test_cli_import_creates_new_version(logged):
    before = (await logged.get("/api/character")).json()["version"]
    out = subprocess.run(
        [sys.executable, "-m", "app.character.cli", "import", "characters/nora.yaml", "--user", "andrea"],
        cwd=API_DIR, capture_output=True, text=True, check=True,
    )
    assert "importata" in out.stdout
    after = (await logged.get("/api/character")).json()
    assert after["version"] == before + 1
    assert after["sheet"]["name"] == "Nora"


def test_levels_become_intensity_instructions():
    sheet = load_sheet_file()
    sensual = next(t for t in sheet.traits if t.name.startswith("sensuale"))
    sensual.level = 100
    sheet.traits[0].level = 5
    prompt = build_system_prompt(sheet, "suggestive", "Andrea")
    assert "intensità 100/100, dominante" in prompt
    assert f"{sheet.traits[0].name} [intensità 5/100, appena accennato" in prompt
    # Anche al massimo, la seduzione resta non esplicita e le regole del servizio restano in coda
    assert "allusiva e non esplicita" in prompt
    assert prompt.rstrip().splitlines()[-1].startswith(f"- {POLICY_RULES['suggestive']}")


def test_old_flaws_as_plain_strings_are_accepted():
    data = load_sheet_file().model_dump()
    data["flaws"] = ["testarda"]
    from app.character.schema import CharacterSheet

    assert CharacterSheet.model_validate(data).flaws[0].level == 50


async def test_patch_levels_saves_new_version_and_changes_prompt(logged):
    current = (await logged.get("/api/character")).json()
    r = await logged.patch(
        "/api/character/levels",
        json={"traits": {"sensuale e seducente": 100}, "tastes": {"musica": 12}, "flaws": {"un po' testarda": 90}},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == current["version"] + 1
    assert next(t for t in body["sheet"]["traits"] if t["name"] == "sensuale e seducente")["level"] == 100
    prompt = (await logged.get("/api/character/prompt")).json()["prompt"]
    assert "sensuale e seducente [intensità 100/100" in prompt
    assert "musica [interesse tiepido" in prompt
    # Senza cambiamenti non nasce una versione nuova
    again = await logged.patch("/api/character/levels", json={"traits": {"sensuale e seducente": 100}})
    assert again.json()["version"] == body["version"]
    # Fuori scala o voci inesistenti: rifiutato
    assert (await logged.patch("/api/character/levels", json={"traits": {"sensuale e seducente": 101}})).status_code == 422
    assert (await logged.patch("/api/character/levels", json={"traits": {"inesistente": 50}})).status_code == 422


async def test_sheet_saved_before_levels_gets_default_levels(logged, user):
    await logged.get("/api/character")
    async with SessionLocal() as db:
        char = await db.scalar(select(Character).where(Character.owner_id == user.id))
        version = await db.scalar(
            select(CharacterVersion).where(
                CharacterVersion.character_id == char.id, CharacterVersion.version == char.active_version
            )
        )
        data = load_sheet_file().model_dump()
        for t in data["traits"] + data["tastes"]:
            del t["level"]
        data["flaws"] = [f["name"] for f in data["flaws"]]
        data["name"] = "Senza livelli"
        version.data = data
        await db.commit()
    sheet = (await logged.get("/api/character")).json()["sheet"]
    assert sheet["name"] == "Senza livelli"
    defaults = load_sheet_file()
    assert [t["level"] for t in sheet["traits"]] == [t.level for t in defaults.traits]
    assert [f["level"] for f in sheet["flaws"]] == [f.level for f in defaults.flaws]


async def test_personality_written_by_hand_goes_into_prompt(logged):
    current = (await logged.get("/api/character")).json()
    sheet = current["sheet"]
    traits = sheet["traits"] + [{"name": "romantica  e  nostalgica", "how": "conserva i biglietti dei concerti", "when": "", "level": 70}]
    body = {
        "traits": traits,
        "flaws": sheet["flaws"][1:],
        "behaviors": ["Ti dà il buongiorno con un emoji di caffè", "  ", "Ti dà il buongiorno con un emoji di caffè"],
        "backstory": ["A 12 anni ha vinto una gara di poesia a Bologna"],
    }
    r = await logged.put("/api/character/personality", json=body)
    assert r.status_code == 200
    saved = r.json()
    assert saved["version"] == current["version"] + 1
    new_trait = saved["sheet"]["traits"][-1]
    assert new_trait["name"] == "romantica e nostalgica" and new_trait["when"] == "in generale"
    assert saved["sheet"]["behaviors"] == ["Ti dà il buongiorno con un emoji di caffè"]
    assert len(saved["sheet"]["flaws"]) == len(sheet["flaws"]) - 1
    # I nuovi tratti hanno subito il loro cursore
    lv = await logged.patch("/api/character/levels", json={"traits": {"romantica e nostalgica": 20}})
    assert lv.status_code == 200
    prompt = (await logged.get("/api/character/prompt")).json()["prompt"]
    assert "romantica e nostalgica [intensità 20/100" in prompt
    assert "Abitudini e modi di fare:\n- Ti dà il buongiorno" in prompt
    assert "## Ricordi della tua vita" in prompt and "gara di poesia" in prompt
    # Stessa roba: nessuna versione nuova
    same = await logged.put("/api/character/personality", json={**body, "traits": lv.json()["sheet"]["traits"]})
    assert same.json()["version"] == lv.json()["version"]
    # Nomi doppi o tratti vuoti: rifiutati
    dup = {**body, "traits": traits + [traits[-1]]}
    assert (await logged.put("/api/character/personality", json=dup)).status_code == 422
    empty = {**body, "traits": [{"name": " ", "how": "x", "when": "y"}]}
    assert (await logged.put("/api/character/personality", json=empty)).status_code == 422


def test_import_keeps_what_was_added_by_hand():
    from app.character.cli import keep_manual_additions
    from app.character.schema import Flaw, Trait

    current = load_sheet_file()
    current.behaviors = ["si morde il labbro quando pensa"]
    current.backstory = ["ha un fratello maggiore"]
    current.traits.append(Trait(name="romantica", how="ricorda gli anniversari", when="sempre", level=80))
    current.flaws.append(Flaw(name="ritardataria", level=40))
    new = load_sheet_file()
    kept = keep_manual_additions(new, current)
    assert new.behaviors == current.behaviors and new.backstory == current.backstory
    assert new.traits[-1].name == "romantica" and new.flaws[-1].name == "ritardataria"
    assert len(kept) == 4
