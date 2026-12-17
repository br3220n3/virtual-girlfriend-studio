import re
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.service import current_user
from app.core.db import get_db, utcnow
from app.notifications import service
from app.notifications.models import KINDS, PushSubscription
from app.notifications.push import send_to_user, vapid_keys
from app.notifications.schedule import allowed_minutes

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

Kind = Literal["buongiorno", "giorno", "sera", "ricordo"]
_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _to_min(v: str) -> int:
    m = _HHMM.match(v)
    if not m:
        raise ValueError("orario nel formato HH:MM")
    return int(m.group(1)) * 60 + int(m.group(2))


def _to_hhmm(m: int | None) -> str | None:
    return None if m is None else f"{m // 60:02d}:{m % 60:02d}"


class SettingsIn(BaseModel):
    enabled: bool
    per_day: int = Field(ge=1, le=5)
    days: list[int] = Field(max_length=7)
    window_start: str
    window_end: str
    quiet_start: str | None = None
    quiet_end: str | None = None
    kinds: list[Kind]
    silent: bool = False

    @field_validator("days")
    @classmethod
    def _days(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("giorni da 0 (lunedì) a 6 (domenica)")
        return sorted(set(v))

    @field_validator("window_start", "window_end")
    @classmethod
    def _time(cls, v: str) -> str:
        _to_min(v)
        return v

    @field_validator("quiet_start", "quiet_end")
    @classmethod
    def _quiet(cls, v: str | None) -> str | None:
        if v:
            _to_min(v)
        return v or None


class SettingsOut(BaseModel):
    enabled: bool
    per_day: int
    days: list[int]
    window_start: str
    window_end: str
    quiet_start: str | None
    quiet_end: str | None
    kinds: list[str]
    silent: bool
    next_at: datetime | None
    kinds_catalog: dict[str, str]
    devices: int
    vapid_public_key: str


async def _out(db: AsyncSession, user: User) -> SettingsOut:
    s = await service.get_settings_row(db, user.id)
    devices = await db.scalar(select(func.count()).select_from(PushSubscription).where(PushSubscription.owner_id == user.id))
    _, public = await vapid_keys(db)
    await db.commit()
    return SettingsOut(
        enabled=s.enabled,
        per_day=s.per_day,
        days=[int(d) for d in s.days],
        window_start=_to_hhmm(s.window_start) or "",
        window_end=_to_hhmm(s.window_end) or "",
        quiet_start=_to_hhmm(s.quiet_start),
        quiet_end=_to_hhmm(s.quiet_end),
        kinds=list(s.kinds),
        silent=s.silent,
        next_at=s.next_at if s.enabled else None,
        kinds_catalog=KINDS,
        devices=int(devices or 0),
        vapid_public_key=public,
    )


@router.get("/settings", response_model=SettingsOut)
async def get_settings(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await _out(db, user)


@router.put("/settings", response_model=SettingsOut)
async def put_settings(body: SettingsIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    s = await service.get_settings_row(db, user.id)
    s.enabled = body.enabled
    s.per_day = body.per_day
    s.days = "".join(str(d) for d in body.days)
    s.window_start, s.window_end = _to_min(body.window_start), _to_min(body.window_end)
    if body.quiet_start and body.quiet_end and body.quiet_start != body.quiet_end:
        s.quiet_start, s.quiet_end = _to_min(body.quiet_start), _to_min(body.quiet_end)
    else:
        s.quiet_start = s.quiet_end = None
    s.kinds = [k for k in KINDS if k in body.kinds]
    s.silent = body.silent
    if s.enabled and not allowed_minutes(service.rules_of(s)):
        raise HTTPException(422, "Con questa fascia oraria e questa pausa non resta nessun minuto libero.")
    s.updated_at = utcnow()
    s.next_at = await service.plan_next(db, s)
    await db.commit()
    return await _out(db, user)


class SubscriptionIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)
    keys: dict[str, str]

    @field_validator("endpoint")
    @classmethod
    def _https(cls, v: str) -> str:
        if not v.startswith("https://"):
            raise ValueError("endpoint non valido")
        return v


@router.post("/subscriptions", status_code=204)
async def subscribe(
    body: SubscriptionIn, request: Request, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    p256dh, auth = body.keys.get("p256dh"), body.keys.get("auth")
    if not p256dh or not auth or len(p256dh) > 200 or len(auth) > 100:
        raise HTTPException(422, "Chiavi del dispositivo mancanti")
    existing = await db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if existing is None:
        existing = PushSubscription(endpoint=body.endpoint, owner_id=user.id, p256dh=p256dh, auth=auth)
        db.add(existing)
    existing.owner_id, existing.p256dh, existing.auth = user.id, p256dh, auth
    existing.user_agent = (request.headers.get("user-agent") or "")[:300] or None
    await db.commit()


class EndpointIn(BaseModel):
    endpoint: str


@router.post("/subscriptions/remove", status_code=204)
async def unsubscribe(body: EndpointIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await db.execute(
        delete(PushSubscription).where(PushSubscription.owner_id == user.id, PushSubscription.endpoint == body.endpoint)
    )
    await db.commit()


class TestOut(BaseModel):
    delivered: int


@router.post("/test", response_model=TestOut)
async def test_push(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Notifica di prova, senza chiamare il modello AI."""
    n = await send_to_user(
        db, user.id, {"title": "Notifiche attive", "body": "Da qui arriveranno i messaggi programmati.", "tag": "vgs-prova", "url": "/"}
    )
    return TestOut(delivered=n)


class NowIn(BaseModel):
    kind: Kind | None = None


class NowOut(BaseModel):
    message_id: uuid.UUID
    content: str
    delivered: int


@router.post("/now", response_model=NowOut)
async def send_now(body: NowIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Genera subito un messaggio spontaneo (usa una chiamata al modello)."""
    blocked = (await service.usage_summary(db, user.id)).blocked_reason()
    if blocked:
        raise HTTPException(429, blocked)
    msg, n = await service.send_now(db, user, body.kind)
    if msg is None:
        raise HTTPException(502, "Il modello non ha risposto. Riprova tra poco.")
    return NowOut(message_id=msg.id, content=msg.content, delivered=n)
