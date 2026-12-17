"""Messaggi spontanei: chi li merita adesso, cosa scrivere, come consegnarli.

Il messaggio è generato dal modello di chat con la scheda del personaggio, i ricordi e gli ultimi
messaggi, salvato nella conversazione più recente e notificato ai dispositivi iscritti.
È un messaggio programmato dalle regole scelte dall'utente: l'app lo etichetta così, sempre.
"""
import asyncio
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.character.prompt import build_system_prompt
from app.character.service import get_or_create_character
from app.conversation.models import Conversation, Message
from app.core.config import get_settings
from app.core.db import SessionLocal, utcnow
from app.images.service import PhotoTagFilter
from app.memory import service as memory
from app.memory.models import Memory
from app.notifications.models import KINDS, SpontaneousSettings
from app.notifications.push import send_to_user
from app.notifications.schedule import Rules, kind_for, next_time
from app.providers.base import SPONTANEOUS_MARKER, ChatMessage, ChatUsage, ProviderError
from app.providers.registry import estimate_cost, get_chat_provider
from app.usage.service import usage_summary

log = logging.getLogger(__name__)

# Un messaggio rimasto indietro di più di così (PC spento, API ferma) non si manda: si passa al prossimo
STALE_AFTER = timedelta(minutes=30)
# Se l'utente ha scritto da poco state già parlando: niente messaggio spontaneo
ACTIVE_CHAT = timedelta(minutes=45)
# Dopo tanti messaggi spontanei di fila senza risposta, ci si ferma finché l'utente non scrive
MAX_UNANSWERED = 2
RECENT_FOR_VARIETY = 8
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MAX_CHARS = 600

KIND_PROMPTS = {
    "buongiorno": "un buongiorno: breve, caldo, con un tocco del tuo carattere (ironia, dolcezza o un pizzico di provocazione).",
    "giorno": "un pensiero durante la giornata: una cosa che ti è venuta in mente, una curiosità, una domanda leggera su come sta andando.",
    "sera": "un pensiero della sera: più morbido e romantico, per chiudere la giornata.",
    "ricordo": "un richiamo a qualcosa di cui avete parlato (un ricordo qui sopra o un argomento rimasto in sospeso negli ultimi messaggi): "
    "chiedi come è andata, riprendi il filo, fai sentire che te ne ricordi.",
}


def rules_of(s: SpontaneousSettings) -> Rules:
    return Rules(s.per_day, s.days, s.window_start, s.window_end, s.quiet_start, s.quiet_end)


def tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


async def last_spontaneous(db: AsyncSession, owner_id: uuid.UUID, limit: int = 1) -> list[Message]:
    return list(
        await db.scalars(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.owner_id == owner_id, Message.spontaneous_kind.is_not(None))
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
    )


async def plan_next(db: AsyncSession, settings: SpontaneousSettings, now: datetime | None = None) -> datetime | None:
    if not settings.enabled or not settings.kinds:
        return None
    now = now or utcnow()
    last = await last_spontaneous(db, settings.owner_id)
    return next_time(rules_of(settings), now, tz(), last[0].created_at if last else None)


async def get_settings_row(db: AsyncSession, owner_id: uuid.UUID) -> SpontaneousSettings:
    row = await db.get(SpontaneousSettings, owner_id)
    if row is None:
        row = SpontaneousSettings(owner_id=owner_id, kinds=list(KINDS))
        db.add(row)
        await db.flush()
    return row


@dataclass
class Skip:
    reason: str


async def why_not_now(db: AsyncSession, user: User, now: datetime) -> Skip | None:
    """Motivi per non mandare un messaggio adesso, anche se è l'ora prevista."""
    blocked = (await usage_summary(db, user.id)).blocked_reason()
    if blocked:
        return Skip("limite dei consumi raggiunto")
    recent = list(
        await db.scalars(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.owner_id == user.id)
            .order_by(Message.created_at.desc())
            .limit(MAX_UNANSWERED + 1)
        )
    )
    last_user = next((m for m in recent if m.role == "user"), None)
    if last_user and now - last_user.created_at < ACTIVE_CHAT:
        return Skip("state già chattando")
    unanswered = 0
    for m in recent:
        if m.role == "user":
            break
        if m.spontaneous_kind:
            unanswered += 1
    if unanswered >= MAX_UNANSWERED:
        return Skip("gli ultimi messaggi spontanei sono ancora senza risposta")
    return None


def _normalize(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


async def _target_conversation(db: AsyncSession, user: User) -> Conversation:
    conv = await db.scalar(
        select(Conversation).where(Conversation.owner_id == user.id).order_by(Conversation.updated_at.desc()).limit(1)
    )
    if conv is None:
        char, _ = await get_or_create_character(db, user)
        conv = Conversation(owner_id=user.id, character_id=char.id, title="Messaggi di Nora")
        db.add(conv)
        await db.flush()
    return conv


async def compose(db: AsyncSession, user: User, kind: str) -> Message | None:
    """Genera e salva il messaggio spontaneo. Restituisce None se il modello non risponde o si ripete."""
    char, sheet = await get_or_create_character(db, user)
    provider = get_chat_provider()
    conv = await _target_conversation(db, user)
    history = list(
        await db.scalars(
            select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at.desc()).limit(12)
        )
    )[::-1]
    query = " ".join(m.content for m in history if m.role == "user")[-1500:] or KIND_PROMPTS[kind]
    remembered = memory.format_for_prompt(await memory.memories_for_prompt(db, user, query), user.display_name)
    previous = [m.content for m in await last_spontaneous(db, user.id, RECENT_FOR_VARIETY)]
    now_local = utcnow().astimezone(tz())
    when = f"{GIORNI[now_local.weekday()]} {now_local:%d/%m}, ore {now_local:%H:%M}"
    system = build_system_prompt(sheet, provider.info.content_policy, user.display_name, remembered)
    task = (
        f"{SPONTANEOUS_MARKER}\n"
        f"Adesso scrivi tu per prima a {user.display_name}, senza che lui ti abbia scritto. È {when}. "
        f"Tipo di messaggio: {KIND_PROMPTS[kind]}\n"
        "Regole: da 1 a 3 frasi brevi, come un messaggio in chat; al massimo una domanda; niente foto e niente tag [FOTO]; "
        "non inventare fatti su di lui che non sono nei ricordi o nei messaggi; non dire che è un messaggio programmato. "
        "Resta un personaggio di fantasia: non affermare di aver vissuto davvero qualcosa fuori da questa storia."
    )
    if previous:
        task += "\nMessaggi spontanei che hai già mandato di recente: non ripeterne frasi, aperture né spunti:\n" + "\n".join(
            f"- {p[:200]}" for p in previous
        )
    prompt = [ChatMessage("system", system)] + [ChatMessage(m.role, m.content) for m in history]  # type: ignore[arg-type]
    prompt.append(ChatMessage("user", task))

    usage = ChatUsage()
    tag = PhotoTagFilter()
    parts: list[str] = []
    try:
        async for chunk in provider.stream(prompt, usage):
            parts.append(tag.feed(chunk))
        parts.append(tag.finish())
    except ProviderError as exc:
        log.warning("Messaggio spontaneo non generato: %s", exc)
        return None
    text = "".join(parts).strip().strip('"«»').strip()[:MAX_CHARS]
    if not text or any(_normalize(text) == _normalize(p) for p in previous):
        log.warning("Messaggio spontaneo vuoto o ripetuto: scartato")
        return None
    msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=text,
        model_id=provider.info.id,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_usd=estimate_cost(provider.info, usage.input_tokens, usage.output_tokens),
        character_version=char.active_version,
        spontaneous_kind=kind,
    )
    db.add(msg)
    conv.updated_at = utcnow()
    await db.commit()
    return msg


async def deliver(db: AsyncSession, user: User, msg: Message, silent: bool) -> int:
    _, sheet = await get_or_create_character(db, user)
    body = msg.content if len(msg.content) <= 180 else msg.content[:177] + "…"
    return await send_to_user(
        db,
        user.id,
        {
            # "messaggio programmato": è una regola scelta dall'utente, non l'iniziativa di una persona
            "title": f"{sheet.name} · messaggio programmato",
            "body": body,
            "tag": "vgs-spontaneo",
            "url": "/",
            "silent": silent,
            "message_id": str(msg.id),
        },
        urgency="low" if silent else "normal",
    )


async def has_memories(db: AsyncSession, user: User) -> bool:
    if not user.memory_enabled:
        return False
    return (await db.scalar(select(Memory.id).where(Memory.owner_id == user.id, Memory.status == "active").limit(1))) is not None


async def send_now(db: AsyncSession, user: User, kind: str | None = None) -> tuple[Message | None, int]:
    """Messaggio spontaneo immediato (pulsante di prova nelle impostazioni)."""
    settings = await get_settings_row(db, user.id)
    if kind is None:
        local = utcnow().astimezone(tz())
        kind = kind_for(local.hour * 60 + local.minute, list(KINDS), await has_memories(db, user)) or "giorno"
    msg = await compose(db, user, kind)
    if msg is None:
        return None, 0
    return msg, await deliver(db, user, msg, settings.silent)


async def run_due(now: datetime | None = None) -> int:
    """Un giro dello scheduler: manda i messaggi arrivati all'ora prevista. Restituisce quanti ne ha mandati."""
    now = now or utcnow()
    sent = 0
    async with SessionLocal() as db:
        # Pianifica chi è attivo ma non ha ancora un orario
        for s in await db.scalars(select(SpontaneousSettings).where(SpontaneousSettings.enabled, SpontaneousSettings.next_at.is_(None))):
            s.next_at = await plan_next(db, s, now)
        await db.commit()
        due = list(
            await db.scalars(
                select(SpontaneousSettings)
                .where(SpontaneousSettings.enabled, SpontaneousSettings.next_at <= now)
                .with_for_update(skip_locked=True)
            )
        )
        jobs = []
        for s in due:
            planned = s.next_at
            user = await db.get(User, s.owner_id)
            # L'orario si sposta subito al prossimo: anche se qualcosa va storto, non si riprova a raffica
            s.next_at = next_time(rules_of(s), now, tz(), planned)
            if user is None or planned is None or now - planned > STALE_AFTER:
                continue
            jobs.append((user, s, planned))
        await db.commit()

        for user, s, planned in jobs:
            skip = await why_not_now(db, user, now)
            local = planned.astimezone(tz())
            kind = kind_for(local.hour * 60 + local.minute, s.kinds, await has_memories(db, user))
            if skip or kind is None:
                log.info("Messaggio spontaneo saltato: %s", skip.reason if skip else "nessun tipo attivo per quest'ora")
                continue
            try:
                msg = await compose(db, user, kind)
                if msg:
                    await deliver(db, user, msg, s.silent)
                    sent += 1
            except Exception:
                log.exception("Messaggio spontaneo non riuscito")
                await db.rollback()
    return sent


async def scheduler_loop() -> None:
    every = get_settings().spontaneous_check_seconds
    if every <= 0:
        return
    while True:
        try:
            await run_due()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Scheduler dei messaggi spontanei")
        await asyncio.sleep(every)
