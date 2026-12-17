"""Web Push con chiavi VAPID (standard, gratuito).

Il server cifra ogni notifica con le chiavi del dispositivo (RFC 8291) e la consegna al servizio push
del browser (per Chrome su Android, i server Google FCM): chi la trasporta non può leggerla.
Il telefono la riceve anche se l'app è chiusa e anche se il PC è raggiungibile solo via Tailscale,
perché è il PC a chiamare il servizio push, non il contrario.
"""
import asyncio
import base64
import json
import logging
import uuid

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush_async
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import utcnow
from app.notifications.models import PushSubscription, ServerKey

log = logging.getLogger(__name__)
_lock = asyncio.Lock()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def generate_vapid_keys() -> tuple[str, str]:
    """(privata, pubblica) in base64url: privata = 32 byte grezzi, pubblica = punto P-256 non compresso."""
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_numbers().private_value.to_bytes(32, "big")
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return _b64(private), _b64(public)


async def vapid_keys(db: AsyncSession) -> tuple[str, str]:
    """Le chiavi VAPID del server: dal .env se ci sono, altrimenti create la prima volta e salvate nel database."""
    s = get_settings()
    if s.vapid_private_key and s.vapid_public_key:
        return s.vapid_private_key, s.vapid_public_key
    async with _lock:
        rows = {k.name: k.value for k in await db.scalars(select(ServerKey).where(ServerKey.name.in_(["vapid_private", "vapid_public"])))}
        if len(rows) == 2:
            return rows["vapid_private"], rows["vapid_public"]
        private, public = generate_vapid_keys()
        db.add_all([ServerKey(name="vapid_private", value=private), ServerKey(name="vapid_public", value=public)])
        await db.commit()
        return private, public


async def send_to_user(db: AsyncSession, owner_id: uuid.UUID, payload: dict, *, urgency: str = "normal") -> int:
    """Manda la notifica a tutti i dispositivi dell'utente. Restituisce quanti l'hanno accettata.

    I dispositivi che il servizio push dichiara scaduti (404/410) vengono tolti.
    """
    subs = list(await db.scalars(select(PushSubscription).where(PushSubscription.owner_id == owner_id)))
    if not subs:
        return 0
    private, _ = await vapid_keys(db)
    data = json.dumps(payload, ensure_ascii=False)
    ok, gone = 0, []
    for sub in subs:
        try:
            await webpush_async(
                {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=data,
                vapid_private_key=private,
                vapid_claims={"sub": get_settings().vapid_subject},
                # Se il telefono è spento per più di 12 ore la notifica si perde: il messaggio resta in chat
                ttl=12 * 3600,
                timeout=15,
                headers={"Urgency": urgency},
            )
            sub.last_ok_at = utcnow()
            ok += 1
        except WebPushException as exc:
            status = exc.status_code
            if status in (404, 410):
                gone.append(sub.id)
            else:
                log.warning("Notifica non consegnata (%s): %s", status, str(exc)[:200])
        except Exception:
            log.exception("Notifica non consegnata")
    if gone:
        await db.execute(delete(PushSubscription).where(PushSubscription.id.in_(gone)))
    await db.commit()
    return ok
