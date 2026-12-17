import json

from tests.conftest import PASSWORD


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


async def test_health(client):
    r = await client.get("/api/health")
    assert r.json() == {"status": "ok", "database": "ok"}


async def test_protected_routes_require_login(client):
    for path in ("/api/auth/me", "/api/character", "/api/conversations"):
        assert (await client.get(path)).status_code == 401


async def test_wrong_password_is_rejected(client, user):
    r = await client.post("/api/auth/login", json={"username": "andrea", "password": "sbagliata"})
    assert r.status_code == 401
    assert "vgs_session" not in r.cookies


async def test_login_rate_limit(client, user):
    for _ in range(5):
        await client.post("/api/auth/login", json={"username": "andrea", "password": "sbagliata"})
    r = await client.post("/api/auth/login", json={"username": "andrea", "password": PASSWORD})
    assert r.status_code == 429


async def test_login_me_logout(logged):
    assert (await logged.get("/api/auth/me")).json() == {"username": "andrea", "display_name": "Andrea"}
    assert (await logged.post("/api/auth/logout")).status_code == 204
    logged.cookies.clear()
    assert (await logged.get("/api/auth/me")).status_code == 401


async def test_character_default_and_rename(logged):
    r = await logged.get("/api/character")
    assert r.status_code == 200
    start = r.json()
    assert start["sheet"]["narrative_age"] >= 21

    r = await logged.patch("/api/character/name", json={"name": "Elena"})
    assert r.json()["sheet"]["name"] == "Elena"
    assert r.json()["version"] == start["version"] + 1

    again = (await logged.get("/api/character")).json()
    assert again["sheet"]["name"] == "Elena"
    # Il resto della scheda non cambia
    assert again["sheet"]["traits"] == start["sheet"]["traits"]


async def test_chat_streams_and_persists(logged):
    conv = (await logged.post("/api/conversations")).json()
    r = await logged.post(f"/api/conversations/{conv['id']}/messages", json={"content": "Ciao, come stai?"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")

    events = parse_sse(r.text)
    kinds = [e for e, _ in events]
    assert kinds[0] == "user" and kinds[-1] == "done"
    assert kinds.count("token") > 3
    streamed = "".join(d["text"] for e, d in events if e == "token").strip()
    done = events[-1][1]
    assert done["content"] == streamed
    assert "Ciao, come stai?" in streamed

    msgs = (await logged.get(f"/api/conversations/{conv['id']}/messages")).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["model_id"] == "mock"

    convs = (await logged.get("/api/conversations")).json()
    assert convs[0]["title"] == "Ciao, come stai?"


async def test_cannot_read_other_users_conversation(logged):
    from app.auth.service import create_user
    from app.core.db import SessionLocal

    conv = (await logged.post("/api/conversations")).json()
    async with SessionLocal() as db:
        await create_user(db, "intruso", "Intruso", "password-intruso-1")
    logged.cookies.clear()
    await logged.post("/api/auth/login", json={"username": "intruso", "password": "password-intruso-1"})
    assert (await logged.get(f"/api/conversations/{conv['id']}/messages")).status_code == 404


async def test_usage_and_daily_limit(logged):
    from app.core.config import get_settings

    conv = (await logged.post("/api/conversations")).json()
    await logged.post(f"/api/conversations/{conv['id']}/messages", json={"content": "uno"})
    usage = (await logged.get("/api/usage")).json()
    assert usage["messages_today"] >= 1
    assert usage["model"]["id"] == "mock" and usage["model"]["free"] is True

    s = get_settings()
    old = s.daily_message_limit
    s.daily_message_limit = usage["messages_today"]
    try:
        r = await logged.post(f"/api/conversations/{conv['id']}/messages", json={"content": "due"})
        assert r.status_code == 429
        assert "limite" in r.json()["detail"]
        msgs = (await logged.get(f"/api/conversations/{conv['id']}/messages")).json()
        assert [m["content"] for m in msgs if m["role"] == "user"] == ["uno"]
    finally:
        s.daily_message_limit = old


async def test_provider_error_reaches_chat(logged, monkeypatch):
    from app.conversation import router as conv_router
    from app.providers.base import ModelInfo, ProviderError

    class Broken:
        info = ModelInfo(id="rotto", adapter="mock", model="x")

        async def stream(self, messages, usage):
            raise ProviderError("Limite di richieste raggiunto")
            yield ""

    monkeypatch.setattr(conv_router, "get_chat_provider", lambda: Broken())
    conv = (await logged.post("/api/conversations")).json()
    r = await logged.post(f"/api/conversations/{conv['id']}/messages", json={"content": "ci sei?"})
    events = parse_sse(r.text)
    assert events[-1] == ("error", {"message": "Limite di richieste raggiunto"})


async def test_cookie_secure_only_behind_https(client, user):
    creds = {"username": "andrea", "password": PASSWORD}
    plain = await client.post("/api/auth/login", json=creds)
    assert "secure" not in plain.headers["set-cookie"].lower()
    https = await client.post("/api/auth/login", json=creds, headers={"X-Forwarded-Proto": "https"})
    cookie = https.headers["set-cookie"].lower()
    assert "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie


async def test_login_rate_limit_ipv6_and_total(client, user):
    from app.core.config import get_settings

    async def attempt(ip, password="sbagliata"):
        r = await client.post(
            "/api/auth/login", json={"username": "andrea", "password": password}, headers={"X-Forwarded-For": ip}
        )
        return r.status_code

    # Indirizzi diversi della stessa linea IPv6 contano insieme
    for i in range(5):
        assert await attempt(f"2001:db8:1:2::{i + 1}") == 401
    assert await attempt("2001:db8:1:2::99", PASSWORD) == 429
    # Tanti IP diversi: scatta il limite totale
    s = get_settings()
    old, s.login_max_failures_total = s.login_max_failures_total, 8
    try:
        for i in range(3):
            assert await attempt(f"198.51.100.{i + 1}") == 401
        assert await attempt("203.0.113.1", PASSWORD) == 429
    finally:
        s.login_max_failures_total = old


async def test_set_password_changes_login_and_closes_sessions(client):
    from app.auth.service import create_user, set_password
    from app.core.db import SessionLocal

    async with SessionLocal() as db:
        await create_user(db, "cambio", "Cambio", PASSWORD)
    assert (await client.post("/api/auth/login", json={"username": "cambio", "password": PASSWORD})).status_code == 200
    async with SessionLocal() as db:
        assert await set_password(db, "Cambio", "password-nuova-456")
        assert not await set_password(db, "nessuno", "password-nuova-456")
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (await client.post("/api/auth/login", json={"username": "cambio", "password": PASSWORD})).status_code == 401
    r = await client.post("/api/auth/login", json={"username": "cambio", "password": "password-nuova-456"})
    assert r.status_code == 200
