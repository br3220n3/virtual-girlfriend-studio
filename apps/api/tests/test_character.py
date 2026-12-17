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
