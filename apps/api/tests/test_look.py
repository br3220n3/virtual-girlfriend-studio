from app.character.look import CATALOG, Look, apply_look, height_cm
from app.character.schema import load_sheet_file
from app.images.service import build_prompt


def test_default_look_matches_reference_face():
    sheet = load_sheet_file()
    appearance, identity = apply_look(Look(), sheet.appearance, sheet.visual_identity)
    assert "very long" in identity.prompt and "auburn" in identity.prompt and "deep green eyes" in identity.prompt
    # Colori uguali al volto di riferimento: nessuna correzione
    assert "not the hair color" not in identity.prompt
    assert appearance.eyes == "verde intenso"
    assert height_cm(1) == 155 and height_cm(100) == 185


def test_changed_colors_override_reference_in_photo_prompt():
    sheet = load_sheet_file()
    look = Look(hair_color="nero", hair_length=20, eye_color="azzurro", bangs=True, freckles=0)
    appearance, identity = apply_look(look, sheet.appearance, sheet.visual_identity)
    assert "jet black" in identity.prompt and "not the hair color of the reference" in identity.prompt
    assert "curtain bangs" in identity.prompt and "without freckles" in identity.prompt
    assert "jet black" in identity.body_prompt
    assert appearance.hair.startswith("nero corvino, a caschetto")
    # Il prompt delle foto usa la nuova descrizione e resta vestito
    p = build_prompt(identity, "at the beach", 1, "selfie")
    assert "jet black" in p and "fully clothed" in p


async def test_look_endpoints(logged):
    r = (await logged.get("/api/character/look")).json()
    assert r["look"] == Look().model_dump()
    assert set(r["catalog"]) == set(CATALOG)
    before = (await logged.get("/api/character")).json()["version"]

    look = {**r["look"], "hair_color": "biondo_miele", "height": 80}
    saved = await logged.put("/api/character/look", json=look)
    assert saved.status_code == 200
    body = saved.json()
    assert body["version"] == before + 1
    assert body["sheet"]["look"]["hair_color"] == "biondo_miele"
    assert "honey blonde" in body["sheet"]["visual_identity"]["prompt"]
    assert "biondo miele" in body["sheet"]["appearance"]["hair"]

    # Stesso aspetto: nessuna nuova versione
    assert (await logged.put("/api/character/look", json=look)).json()["version"] == before + 1
    # Valori fuori catalogo o fuori scala: rifiutati
    assert (await logged.put("/api/character/look", json={**look, "hair_color": "verde_alieno"})).status_code == 422
    assert (await logged.put("/api/character/look", json={**look, "height": 300})).status_code == 422


def test_body_sliders_reach_photo_prompt():
    sheet = load_sheet_file()
    look = Look(tone=80, waist=30, hips=70, height=70)
    appearance, identity = apply_look(look, sheet.appearance, sheet.visual_identity)
    assert "toned athletic" in identity.body_prompt and "slim waist and curvy hips" in identity.body_prompt
    assert "long legs" in identity.body_prompt
    assert "tonica e atletica" in appearance.skin
