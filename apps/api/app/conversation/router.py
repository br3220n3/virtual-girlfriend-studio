import json
import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.service import current_user
from app.character.prompt import build_system_prompt
from app.character.service import get_or_create_character
from app.conversation.models import Conversation, Message
from app.core.config import get_settings
from app.core.db import SessionLocal, get_db, utcnow
from app.images.service import PHOTO_RULES, ImageError, PhotoTagFilter, check_scene, generate_image, requested_scene
from app.memory import service as memory
from app.providers.base import ChatMessage, ChatUsage, ProviderError
from app.providers.registry import estimate_cost, get_chat_provider
from app.usage.service import usage_summary
from app.voice.service import VOICE_RULES

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    updated_at: datetime


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    created_at: datetime
    model_id: str | None = None
    image_url: str | None = None
    spontaneous_kind: str | None = None


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    # Arriva da una chiamata: la risposta verrà letta ad alta voce
    voice: bool = False


def _message_out(m: Message) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        created_at=m.created_at,
        model_id=m.model_id,
        image_url=f"/api/images/{m.image_name}" if m.image_name else None,
        spontaneous_kind=m.spontaneous_kind,
    )


def _for_model(m: Message) -> ChatMessage:
    """Nella cronologia le foto già mandate compaiono col loro tag: il modello sa cosa ha mostrato."""
    text = f"{m.content}\n[FOTO: {m.image_scene}]" if m.image_name and m.image_scene else m.content
    return ChatMessage(m.role, text)  # type: ignore[arg-type]


async def _own_conversation(db: AsyncSession, user: User, conversation_id: uuid.UUID) -> Conversation:
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.owner_id != user.id:
        raise HTTPException(404, "Conversazione non trovata")
    return conv


@router.get("", response_model=list[ConversationOut])
async def list_conversations(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(
        select(Conversation).where(Conversation.owner_id == user.id).order_by(Conversation.updated_at.desc())
    )
    return [ConversationOut(id=c.id, title=c.title, updated_at=c.updated_at) for c in rows]


@router.post("", response_model=ConversationOut, status_code=201)
async def create_conversation(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    char, sheet = await get_or_create_character(db, user)
    conv = Conversation(owner_id=user.id, character_id=char.id)
    db.add(conv)
    await db.commit()
    # Iniziando una conversazione nuova, i messaggi rimasti in sospeso nelle altre diventano ricordi
    if user.memory_enabled:
        for other in await memory.conversations_with_pending(db, user.id, exclude=conv.id):
            memory.schedule_extraction(user.id, other.id, sheet.name)
    return ConversationOut(id=conv.id, title=conv.title, updated_at=conv.updated_at)


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(
    conversation_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    await _own_conversation(db, user, conversation_id)
    rows = await db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at)
    )
    return [_message_out(m) for m in rows]


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/{conversation_id}/messages")
async def send_message(
    conversation_id: uuid.UUID,
    body: MessageIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Salva il messaggio e restituisce la risposta in streaming (Server-Sent Events).

    Eventi: `user` (messaggio salvato), `token` (pezzo di risposta), `photo` (sta creando una foto),
    `done` (risposta salvata), `error`.
    """
    conv = await _own_conversation(db, user, conversation_id)
    char, sheet = await get_or_create_character(db, user)
    provider = get_chat_provider()

    # Controllo consumi prima di spendere: se un limite è raggiunto non chiamiamo il modello
    blocked = (await usage_summary(db, user.id)).blocked_reason()
    if blocked:
        raise HTTPException(429, blocked)

    user_msg = Message(conversation_id=conv.id, role="user", content=body.content.strip())
    db.add(user_msg)
    if conv.title == "Nuova conversazione":
        conv.title = body.content.strip()[:60]
    conv.updated_at = utcnow()
    await db.commit()

    history = list(
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.desc())
            .limit(get_settings().history_messages)
        )
    )[::-1]
    remembered = memory.format_for_prompt(
        await memory.memories_for_prompt(db, user, body.content.strip()), user.display_name
    )
    system = build_system_prompt(sheet, provider.info.content_policy, user.display_name, remembered)
    rules = f"{PHOTO_RULES}\n\n{VOICE_RULES}" if body.voice else PHOTO_RULES
    prompt = [ChatMessage("system", f"{system}\n\n{rules}")]
    prompt += [_for_model(m) for m in history]
    user_out = _message_out(user_msg)
    user_text = user_msg.content
    char_version = char.active_version
    user_id, memory_on, extract_every, char_name = user.id, user.memory_enabled, get_settings().memory_extract_every, sheet.name

    async def events():
        yield _sse("user", user_out.model_dump())
        usage = ChatUsage()
        parts: list[str] = []
        tag = PhotoTagFilter()
        try:
            async for chunk in provider.stream(prompt, usage):
                if text := tag.feed(chunk):
                    parts.append(text)
                    yield _sse("token", {"text": text})
            if text := tag.finish():
                parts.append(text)
                yield _sse("token", {"text": text})
        except ProviderError as exc:
            yield _sse("error", {"message": str(exc)})
            return
        except Exception:
            log.exception("Errore del provider %s", provider.info.id)
            yield _sse("error", {"message": "Il modello non ha risposto. Riprova tra poco."})
            return

        scene = tag.scene or requested_scene(user_text)
        content = "".join(parts).strip() or ("Ecco la foto." if scene else "")
        photo_error = ""

        # La sessione della richiesta potrebbe essere già chiusa: ne apriamo una dedicata.
        async with SessionLocal() as s:
            reply = Message(
                conversation_id=conversation_id,
                role="assistant",
                content=content,
                model_id=provider.info.id,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cost_usd=estimate_cost(provider.info, usage.input_tokens, usage.output_tokens),
                character_version=char_version,
            )
            s.add(reply)
            # Il testo si salva subito: se la foto fallisce o la pagina si chiude, la risposta resta
            await s.commit()
            if scene:
                yield _sse("photo", {"status": "creating"})
                try:
                    check_scene(user_text)
                    reply.image_name = (await generate_image(sheet, scene)).name
                    reply.image_scene = scene
                    await s.commit()
                except ImageError as exc:
                    photo_error = str(exc)
                except Exception:
                    log.exception("Foto in chat non riuscita")
                    photo_error = "La foto non è riuscita. Riprova tra poco."
            out = _message_out(reply)
            # Ogni N messaggi dell'utente, i ricordi si aggiornano in sottofondo
            fresh = await s.get(Conversation, conversation_id)
            if memory_on and extract_every > 0 and fresh and await memory.pending_user_messages(s, fresh) >= extract_every:
                memory.schedule_extraction(user_id, conversation_id, char_name)
        yield _sse("done", out.model_dump())
        if photo_error:
            yield _sse("error", {"message": photo_error})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
