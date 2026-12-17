"""Memory Engine: estrazione, recupero nel prompt, gestione dei ricordi e interruttore."""
from app.core.config import get_settings
from app.memory import service
from tests.test_api import parse_sse


async def _say(client, conv_id: str, text: str):
    r = await client.post(f"/api/conversations/{conv_id}/messages", json={"content": text})
    assert r.status_code == 200
    return parse_sse(r.text)


async def _reset(client):
    await client.put("/api/memories/settings", json={"enabled": True})
    assert (await client.delete("/api/memories", params={"confirm": "CANCELLA"})).status_code == 204


async def test_parse_actions_tolerates_text_around_json():
    text = 'Ecco:\n```json\n{"actions": [{"op": "add", "content": "Ha un gatto"}, "spazzatura"]}\n```'
    assert service.parse_actions(text) == [{"op": "add", "content": "Ha un gatto"}]


async def test_manual_memory_crud_and_search(logged):
    await _reset(logged)
    r = await logged.post("/api/memories", json={"category": "fact", "content": "Il cane di Andrea si chiama Pippo", "importance": 5})
    assert r.status_code == 201
    dog = r.json()
    await logged.post("/api/memories", json={"category": "preference", "content": "Andrea adora la pizza napoletana"})

    found = (await logged.get("/api/memories", params={"q": "come si chiama il cane?"})).json()
    assert found[0]["id"] == dog["id"] and found[0]["similarity"] > 0

    r = await logged.patch(f"/api/memories/{dog['id']}", json={"content": "Il cane di Andrea si chiama Pippo, è un beagle", "status": "archived"})
    assert r.json()["status"] == "archived" and "beagle" in r.json()["content"]
    assert len((await logged.get("/api/memories", params={"status": "active"})).json()) == 1

    assert (await logged.delete(f"/api/memories/{dog['id']}")).status_code == 204
    assert len((await logged.get("/api/memories")).json()) == 1
    export = (await logged.get("/api/memories/export")).json()
    assert [m["content"] for m in export["memories"]] == ["Andrea adora la pizza napoletana"]


async def test_delete_all_needs_confirmation(logged):
    assert (await logged.delete("/api/memories")).status_code == 422
    assert (await logged.delete("/api/memories", params={"confirm": "si"})).status_code == 422


async def test_extraction_every_n_messages_and_recall_in_prompt(logged, monkeypatch):
    await _reset(logged)
    s = get_settings()
    monkeypatch.setattr(s, "memory_extract_every", 3)
    conv = (await logged.post("/api/conversations")).json()

    await _say(logged, conv["id"], "Ciao!")
    await _say(logged, conv["id"], "ricorda che mia sorella si chiama Giulia")
    await service.wait_for_background()
    assert (await logged.get("/api/memories")).json() == []  # ancora sotto la soglia

    await _say(logged, conv["id"], "Oggi giornata lunga")
    await service.wait_for_background()
    memories = (await logged.get("/api/memories")).json()
    assert [m["content"] for m in memories] == ["mia sorella si chiama Giulia"]
    assert memories[0]["source"] == "auto"

    state = (await logged.get("/api/memories/state")).json()
    assert state["last_run"]["added"] == 1 and state["pending_conversations"] == 0

    # Il ricordo entra nel prompt quando il messaggio c'entra
    captured = {}
    from app.conversation import router as conv_router

    real = conv_router.build_system_prompt

    def spy(*args):
        captured["prompt"] = real(*args)
        return captured["prompt"]

    monkeypatch.setattr(conv_router, "build_system_prompt", spy)
    await _say(logged, conv["id"], "Sai come si chiama mia sorella?")
    assert "## Ricordi" in captured["prompt"] and "Giulia" in captured["prompt"]
    used = (await logged.get("/api/memories")).json()[0]
    assert used["use_count"] >= 1


async def test_contradiction_archives_old_memory(logged, monkeypatch):
    await _reset(logged)
    monkeypatch.setattr(get_settings(), "memory_extract_every", 1)
    await logged.post("/api/memories", json={"content": "Andrea lavora in banca"})
    conv = (await logged.post("/api/conversations")).json()
    await _say(logged, conv["id"], "dimentica banca")
    await service.wait_for_background()
    memories = (await logged.get("/api/memories")).json()
    assert memories[0]["status"] == "archived"


async def test_memory_off_means_no_extraction_and_no_recall(logged, monkeypatch):
    await _reset(logged)
    monkeypatch.setattr(get_settings(), "memory_extract_every", 1)
    await logged.post("/api/memories", json={"content": "Andrea ha un gatto di nome Fuffi", "importance": 5})
    state = (await logged.put("/api/memories/settings", json={"enabled": False})).json()
    assert state["enabled"] is False

    from app.conversation import router as conv_router

    captured = {}
    real = conv_router.build_system_prompt
    monkeypatch.setattr(conv_router, "build_system_prompt", lambda *a: captured.setdefault("p", real(*a)))
    conv = (await logged.post("/api/conversations")).json()
    await _say(logged, conv["id"], "ricorda che il mio gatto si chiama Fuffi")
    await service.wait_for_background()
    assert "Fuffi" not in captured["p"]
    assert len((await logged.get("/api/memories")).json()) == 1
    assert (await logged.post("/api/memories/extract")).status_code == 409

    # Riaccesa: i messaggi scritti a memoria spenta non vengono letti
    await logged.put("/api/memories/settings", json={"enabled": True})
    assert (await logged.post("/api/memories/extract")).json()["added"] == 0


async def test_extract_now_and_pending_on_new_conversation(logged, monkeypatch):
    await _reset(logged)
    monkeypatch.setattr(get_settings(), "memory_extract_every", 50)
    conv = (await logged.post("/api/conversations")).json()
    await _say(logged, conv["id"], "ricorda che domani ho il dentista")
    assert (await logged.get("/api/memories/state")).json()["pending_conversations"] >= 1
    result = (await logged.post("/api/memories/extract")).json()
    assert result["added"] == 1
    assert (await logged.get("/api/memories/state")).json()["pending_conversations"] == 0

    await _say(logged, conv["id"], "ricorda che amo il jazz")
    await logged.post("/api/conversations")  # nuova conversazione: la vecchia viene elaborata
    await service.wait_for_background()
    contents = {m["content"] for m in (await logged.get("/api/memories")).json()}
    assert "amo il jazz" in contents


async def test_memories_are_private(logged):
    from app.auth.service import create_user
    from app.core.db import SessionLocal

    await _reset(logged)
    mine = (await logged.post("/api/memories", json={"content": "Segreto di Andrea"})).json()
    async with SessionLocal() as db:
        await create_user(db, "curioso", "Curioso", "password-curioso-1")
    logged.cookies.clear()
    await logged.post("/api/auth/login", json={"username": "curioso", "password": "password-curioso-1"})
    assert (await logged.get("/api/memories")).json() == []
    assert (await logged.patch(f"/api/memories/{mine['id']}", json={"status": "archived"})).status_code == 404
    assert (await logged.delete(f"/api/memories/{mine['id']}")).status_code == 404
