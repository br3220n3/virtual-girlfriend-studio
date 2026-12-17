"""Messaggi spontanei: pianificazione, impostazioni, generazione e notifiche."""
import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, select, update

from app.conversation.models import Conversation, Message
from app.core.db import SessionLocal, utcnow
from app.notifications import push, service
from app.notifications.models import PushSubscription, SpontaneousSettings
from app.notifications.schedule import Rules, allowed_minutes, blocks, kind_for, next_time

ROME = ZoneInfo("Europe/Rome")


def local(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=ROME)


# ---------------------------------------------------------------- pianificazione


def test_allowed_minutes_window_and_quiet():
    r = Rules(2, "0123456", 9 * 60, 18 * 60, 12 * 60, 14 * 60)
    mins = allowed_minutes(r)
    assert mins[0] == 9 * 60 and mins[-1] == 18 * 60 - 1
    assert 13 * 60 not in mins and len(mins) == 7 * 60


def test_blocks_split_evenly():
    parts = blocks(Rules(3, "0123456", 9 * 60, 21 * 60))
    assert [len(p) for p in parts] == [240, 240, 240]


def test_next_time_inside_window_and_on_allowed_days():
    r = Rules(2, "0123456", 9 * 60, 21 * 60)
    rng = random.Random(1)
    # Mercoledì 16/12/2026 alle 07:00: il primo messaggio cade nel primo blocco, 09:00-15:00
    t = next_time(r, local(2026, 12, 16, 7), ROME, rng=rng)
    assert t.date() == datetime(2026, 12, 16).date() and 9 <= t.hour < 15
    # Solo sabato (5): da mercoledì salta a sabato
    t = next_time(Rules(1, "5", 9 * 60, 21 * 60), local(2026, 12, 16, 7), ROME, rng=rng)
    assert t.weekday() == 5


def test_next_time_one_per_block_and_min_gap():
    r = Rules(2, "0123456", 9 * 60, 21 * 60)
    sent = local(2026, 12, 16, 14, 50)  # nel primo blocco
    t = next_time(r, local(2026, 12, 16, 14, 51), ROME, last_sent=sent, rng=random.Random(2))
    assert t >= sent + timedelta(hours=2) and t.hour >= 15
    # Dopo l'ultimo blocco del giorno si passa a domani mattina
    t = next_time(r, local(2026, 12, 16, 20, 59), ROME, last_sent=local(2026, 12, 16, 20), rng=random.Random(3))
    assert t.date() == datetime(2026, 12, 17).date() and t.hour < 15


def test_next_time_window_across_midnight():
    r = Rules(1, "0123456", 22 * 60, 1 * 60)
    t = next_time(r, local(2026, 12, 16, 23, 30), ROME, rng=random.Random(4))
    assert t > local(2026, 12, 16, 23, 30) and (t.hour >= 23 or t.hour < 1)


def test_no_slots_returns_none():
    assert next_time(Rules(2, "", 9 * 60, 21 * 60), local(2026, 12, 16, 7), ROME) is None
    assert next_time(Rules(2, "0123456", 9 * 60, 9 * 60), local(2026, 12, 16, 7), ROME) is None


def test_kind_for_time_of_day():
    every = ["buongiorno", "giorno", "sera", "ricordo"]
    rng = random.Random(0)
    assert kind_for(8 * 60, ["buongiorno", "giorno", "sera"], True, rng) == "buongiorno"
    assert kind_for(21 * 60, ["buongiorno", "sera"], False, rng) == "sera"
    assert kind_for(21 * 60, ["buongiorno"], False, rng) is None
    assert kind_for(14 * 60, every, True, rng) in ("giorno", "ricordo")


# ---------------------------------------------------------------- API


@pytest.fixture
def pushes(monkeypatch):
    """Sostituisce l'invio vero: registra le notifiche e simula i dispositivi scaduti."""
    sent = []

    async def fake(sub, data=None, **kwargs):
        if "scaduto" in sub["endpoint"]:
            class R:
                status = 410
            raise push.WebPushException("gone", response=R())
        sent.append((sub["endpoint"], data, kwargs))

    monkeypatch.setattr(push, "webpush_async", fake)
    return sent


async def _clean(user):
    async with SessionLocal() as db:
        await db.execute(delete(PushSubscription))
        await db.execute(delete(SpontaneousSettings))
        await db.execute(delete(Conversation).where(Conversation.owner_id == user.id))
        await db.commit()


SETTINGS = {
    "enabled": True, "per_day": 2, "days": [0, 1, 2, 3, 4, 5, 6], "window_start": "08:30", "window_end": "22:30",
    "quiet_start": None, "quiet_end": None, "kinds": ["buongiorno", "giorno", "sera", "ricordo"], "silent": False,
}


async def test_settings_default_off_and_update(logged, user):
    await _clean(user)
    r = (await logged.get("/api/notifications/settings")).json()
    assert r["enabled"] is False and r["next_at"] is None and len(r["vapid_public_key"]) > 80
    # La chiave resta la stessa
    assert (await logged.get("/api/notifications/settings")).json()["vapid_public_key"] == r["vapid_public_key"]

    r = await logged.put("/api/notifications/settings", json={**SETTINGS, "quiet_start": "13:00", "quiet_end": "14:00", "days": [4, 0, 0]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["enabled"] and out["days"] == [0, 4] and out["quiet_start"] == "13:00" and out["next_at"]
    nxt = datetime.fromisoformat(out["next_at"]).astimezone(ROME)
    assert nxt.weekday() in (0, 4) and not (13 <= nxt.hour < 14)

    bad = await logged.put("/api/notifications/settings", json={**SETTINGS, "window_start": "25:00"})
    assert bad.status_code == 422
    empty = await logged.put("/api/notifications/settings", json={**SETTINGS, "window_start": "09:00", "window_end": "10:00", "quiet_start": "08:00", "quiet_end": "11:00"})
    assert empty.status_code == 422


async def test_subscribe_test_push_and_expired_device(logged, user, pushes):
    await _clean(user)
    sub = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "x" * 87, "auth": "y" * 22}}
    assert (await logged.post("/api/notifications/subscriptions", json=sub)).status_code == 204
    assert (await logged.post("/api/notifications/subscriptions", json=sub)).status_code == 204  # idempotente
    dead = {**sub, "endpoint": "https://fcm.googleapis.com/fcm/send/scaduto"}
    await logged.post("/api/notifications/subscriptions", json=dead)
    assert (await logged.get("/api/notifications/settings")).json()["devices"] == 2

    r = await logged.post("/api/notifications/test")
    assert r.json()["delivered"] == 1 and len(pushes) == 1
    # Il dispositivo scaduto è stato tolto
    assert (await logged.get("/api/notifications/settings")).json()["devices"] == 1

    assert (await logged.post("/api/notifications/subscriptions/remove", json={"endpoint": sub["endpoint"]})).status_code == 204
    assert (await logged.get("/api/notifications/settings")).json()["devices"] == 0
    assert (await logged.post("/api/notifications/subscriptions", json={**sub, "endpoint": "http://insicuro"})).status_code == 422


async def test_send_now_saves_labelled_message_and_notifies(logged, user, pushes):
    await _clean(user)
    await logged.post("/api/notifications/subscriptions", json={"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "x" * 87, "auth": "y" * 22}})
    r = await logged.post("/api/notifications/now", json={"kind": "buongiorno"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["delivered"] == 1 and "buongiorno" in body["content"]
    payload = pushes[-1][1]
    assert "messaggio programmato" in payload and "[FOTO" not in payload

    conv = (await logged.get("/api/conversations")).json()[0]
    msgs = (await logged.get(f"/api/conversations/{conv['id']}/messages")).json()
    assert msgs[-1]["spontaneous_kind"] == "buongiorno" and msgs[-1]["role"] == "assistant"


async def _set_due(user, planned):
    async with SessionLocal() as db:
        await db.execute(update(SpontaneousSettings).where(SpontaneousSettings.owner_id == user.id).values(next_at=planned))
        await db.commit()


async def test_scheduler_sends_when_due_and_respects_rules(logged, user, pushes):
    await _clean(user)
    await logged.put("/api/notifications/settings", json=SETTINGS)
    now = utcnow()

    # Non ancora l'ora: niente
    await _set_due(user, now + timedelta(minutes=5))
    assert await service.run_due(now) == 0

    # In ritardo di ore (PC spento): saltato e ripianificato
    await _set_due(user, now - timedelta(hours=3))
    assert await service.run_due(now) == 0
    async with SessionLocal() as db:
        assert (await db.get(SpontaneousSettings, user.id)).next_at > now

    # All'ora giusta: messaggio salvato in chat, prossimo orario spostato in avanti
    await _set_due(user, now - timedelta(minutes=1))
    assert await service.run_due(now) == 1
    async with SessionLocal() as db:
        s = await db.get(SpontaneousSettings, user.id)
        assert s.next_at >= now + timedelta(hours=1)
        kinds = list(await db.scalars(select(Message.spontaneous_kind).where(Message.spontaneous_kind.is_not(None))))
        assert len(kinds) == 1

    # Un secondo senza risposta va ancora; il terzo di fila no
    await _set_due(user, now - timedelta(minutes=1))
    assert await service.run_due(now) == 1
    await _set_due(user, now - timedelta(minutes=1))
    assert await service.run_due(now) == 0

    # Se l'utente ha appena scritto, non lo si interrompe
    conv = (await logged.get("/api/conversations")).json()[0]
    await logged.post(f"/api/conversations/{conv['id']}/messages", json={"content": "eccomi"})
    await _set_due(user, utcnow() - timedelta(minutes=1))
    assert await service.run_due(utcnow()) == 0

    # Spento: niente
    await logged.put("/api/notifications/settings", json={**SETTINGS, "enabled": False})
    await _set_due(user, utcnow() - timedelta(minutes=1))
    assert await service.run_due(utcnow()) == 0


def test_vapid_keys_format():
    private, public = push.generate_vapid_keys()
    import base64
    assert len(base64.urlsafe_b64decode(private + "==")) == 32
    assert base64.urlsafe_b64decode(public + "==")[0] == 4
    from py_vapid import Vapid
    assert Vapid.from_string(private_key=private).sign({"sub": "mailto:a@b.c", "aud": "https://x.y", "exp": 9999999999})
