"""Logica della memoria: recupero dei ricordi per il prompt ed estrazione dalle conversazioni.

Come funziona, in breve:
1. Ogni VGS_MEMORY_EXTRACT_EVERY messaggi dell'utente, in sottofondo, il modello legge i messaggi nuovi
   insieme ai ricordi già esistenti più vicini e risponde con azioni: aggiungi, aggiorna, archivia.
   Così un'informazione che cambia ("ho cambiato lavoro") aggiorna il ricordo invece di duplicarlo.
2. A ogni messaggio, i ricordi più pertinenti (ricerca per significato con pgvector) e quelli
   importanti entrano nel prompt di sistema.
3. L'utente vede, modifica, archivia e cancella tutto dalla pagina Ricordi, e può spegnere la memoria.
"""
import asyncio
import json
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.conversation.models import Conversation, Message
from app.core.config import get_settings
from app.core.db import SessionLocal, utcnow
from app.memory.models import CATEGORIES, Memory, MemoryRun
from app.providers.base import MEMORY_EXTRACTION_MARKER, ChatMessage, ChatUsage, ProviderError, complete
from app.providers.registry import estimate_cost, get_embedding_provider, get_memory_provider

log = logging.getLogger(__name__)

MAX_MESSAGES_PER_RUN = 30
MAX_CHARS_PER_MESSAGE = 1200
RELATED_FOR_EXTRACTION = 15


# ---------------------------------------------------------------------------- embedding


async def embed_texts(texts: list[str]) -> tuple[str, list[list[float]]]:
    provider = get_embedding_provider()
    return provider.info.id, await provider.embed(texts)


async def set_embedding(memory: Memory) -> None:
    model_id, [vec] = await embed_texts([memory.content])
    memory.embedding, memory.embedding_model = vec, model_id


async def reembed_stale(db: AsyncSession) -> int:
    """Ricalcola i vettori dei ricordi fatti con un altro modello di embedding (o senza vettore)."""
    model_id = get_embedding_provider().info.id
    stale = list(
        await db.scalars(
            select(Memory).where(or_(Memory.embedding_model.is_(None), Memory.embedding_model != model_id))
        )
    )
    for start in range(0, len(stale), 64):
        chunk = stale[start : start + 64]
        _, vectors = await embed_texts([m.content for m in chunk])
        for m, v in zip(chunk, vectors, strict=True):
            m.embedding, m.embedding_model = v, model_id
    await db.commit()
    return len(stale)


def _usable(owner_id: uuid.UUID):
    """Condizioni dei ricordi utilizzabili: dell'utente, attivi, non scaduti."""
    now = utcnow()
    return (
        Memory.owner_id == owner_id,
        Memory.status == "active",
        or_(Memory.expires_at.is_(None), Memory.expires_at > now),
    )


async def search(
    db: AsyncSession, owner_id: uuid.UUID, query: str, limit: int, *, only_usable: bool = True,
    min_similarity: float | None = None,
) -> list[tuple[Memory, float]]:
    """Ricordi ordinati per somiglianza di significato con `query` (similarità coseno, 0-1)."""
    model_id, [vec] = await embed_texts([query])
    distance = Memory.embedding.cosine_distance(vec)
    stmt = select(Memory, distance).where(Memory.owner_id == owner_id, Memory.embedding_model == model_id)
    if only_usable:
        stmt = stmt.where(*_usable(owner_id))
    if min_similarity is not None:
        stmt = stmt.where(distance <= 1 - min_similarity)
    rows = (await db.execute(stmt.order_by(distance).limit(limit))).all()
    return [(m, 1 - float(d)) for m, d in rows]


# ---------------------------------------------------------------------------- recupero per il prompt


async def memories_for_prompt(db: AsyncSession, user: User, user_text: str) -> list[Memory]:
    """I ricordi da mettere nel prompt: quelli importanti più quelli pertinenti al messaggio."""
    if not user.memory_enabled:
        return []
    s = get_settings()
    core = list(
        await db.scalars(
            select(Memory)
            .where(*_usable(user.id), Memory.importance >= 4)
            .order_by(Memory.importance.desc(), Memory.updated_at.desc())
            .limit(s.memory_core_limit)
        )
    )
    try:
        related = [m for m, _ in await search(db, user.id, user_text, s.memory_top_k, min_similarity=s.memory_min_similarity)]
    except Exception:
        # Se il modello di embedding non è pronto la chat va avanti con i soli ricordi importanti
        log.exception("Ricerca dei ricordi non riuscita")
        related = []
    chosen: dict[uuid.UUID, Memory] = {m.id: m for m in core}
    for m in related:
        chosen.setdefault(m.id, m)
    if chosen:
        await db.execute(
            update(Memory)
            .where(Memory.id.in_(chosen.keys()))
            .values(last_used_at=utcnow(), use_count=Memory.use_count + 1)
        )
        await db.commit()
    return list(chosen.values())


def format_for_prompt(memories: list[Memory], user_name: str, today: datetime | None = None) -> str:
    if not memories:
        return ""
    today = today or utcnow()
    by_cat: dict[str, list[str]] = {}
    for m in memories:
        when = f" (annotato il {m.created_at:%d/%m/%Y})" if m.category in ("episode", "temporary") else ""
        by_cat.setdefault(m.category, []).append(f"- {m.content}{when}")
    lines = [
        f"Quello che ricordi di {user_name} dalle conversazioni passate (oggi è il {today:%d/%m/%Y}). "
        "Usalo con naturalezza quando c'entra, senza elencarlo e senza dire che lo stai leggendo da appunti. "
        "Se qualcosa sembra superato, chiedi con delicatezza."
    ]
    for cat, label in CATEGORIES.items():
        if cat in by_cat:
            lines.append(f"{label}:")
            lines += by_cat[cat]
    return "\n".join(lines)


# ---------------------------------------------------------------------------- estrazione

EXTRACTION_PROMPT = f"""{MEMORY_EXTRACTION_MARKER}
Sei il modulo di memoria di un'app di conversazione con un personaggio AI ({{character}}).
Leggi i messaggi nuovi e decidi cosa ricordare a lungo di {{user}}, l'utente.

Salva solo informazioni utili tra giorni o mesi: fatti della sua vita (persone, animali, lavoro, luoghi),
preferenze e gusti, momenti importanti vissuti insieme nella conversazione, argomenti a cui tiene,
impegni o situazioni temporanee (esame domani, viaggio la prossima settimana).
Non salvare: saluti, chiacchiere senza contenuto, cose dette dal personaggio su di sé, dettagli banali,
dati sensibili che {{user}} non ha chiesto esplicitamente di ricordare (password, documenti, numeri di carte).

Ogni ricordo è una frase breve in italiano, in terza persona, autosufficiente
(es. "Il cane di {{user}} si chiama Pippo, è un beagle").

Confrontali con i RICORDI ESISTENTI:
- se un'informazione c'è già, non duplicarla;
- se è cambiata o va precisata, aggiorna quel ricordo (op "update" con il suo numero);
- se non è più vera o {{user}} chiede di dimenticarla, archiviala (op "archive" con il suo numero);
- se {{user}} chiede esplicitamente di ricordare qualcosa, salvalo con importanza alta.

Categorie: fact (fatti su di lui), preference (gusti e preferenze), episode (momenti condivisi),
topic (argomenti ricorrenti), temporary (vale per poco: indica expires_in_days).
Importanza da 1 a 5: 5 = fondamentale (nome, persone care), 3 = utile, 1 = curiosità.

Rispondi SOLO con un oggetto JSON, senza altro testo:
{{{{"actions": [
  {{{{"op": "add", "category": "fact", "content": "...", "importance": 3}}}},
  {{{{"op": "add", "category": "temporary", "content": "...", "importance": 3, "expires_in_days": 7}}}},
  {{{{"op": "update", "id": 2, "content": "...", "importance": 4}}}},
  {{{{"op": "archive", "id": 5}}}}
]}}}}
Se non c'è niente da ricordare: {{{{"actions": []}}}}"""


@dataclass
class RunResult:
    added: int = 0
    updated: int = 0
    archived: int = 0
    error: str | None = None


def parse_actions(text: str) -> list[dict]:
    """Estrae la lista di azioni dalla risposta del modello, tollerando testo attorno al JSON."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("Nessun JSON nella risposta")
    data = json.loads(match.group(0))
    actions = data.get("actions", []) if isinstance(data, dict) else []
    return [a for a in actions if isinstance(a, dict)]


def _clean_content(value) -> str | None:
    text = " ".join(str(value or "").split())
    return text[:500] if len(text) >= 3 else None


def _importance(value, default: int = 3) -> int:
    try:
        return max(1, min(5, int(value)))
    except (TypeError, ValueError):
        return default


def _expires(action: dict, category: str) -> datetime | None:
    days = action.get("expires_in_days")
    if category != "temporary" and not days:
        return None
    try:
        days = int(days) if days else 14
    except (TypeError, ValueError):
        days = 14
    return utcnow() + timedelta(days=max(1, min(days, 365)))


async def _pending_messages(db: AsyncSession, conv: Conversation) -> list[Message]:
    stmt = select(Message).where(Message.conversation_id == conv.id)
    if conv.memory_checkpoint_at:
        stmt = stmt.where(Message.created_at > conv.memory_checkpoint_at)
    return list(await db.scalars(stmt.order_by(Message.created_at)))


async def pending_user_messages(db: AsyncSession, conv: Conversation) -> int:
    stmt = select(func.count()).select_from(Message).where(Message.conversation_id == conv.id, Message.role == "user")
    if conv.memory_checkpoint_at:
        stmt = stmt.where(Message.created_at > conv.memory_checkpoint_at)
    return int(await db.scalar(stmt) or 0)


async def extract_from_conversation(db: AsyncSession, user: User, conv: Conversation, character_name: str) -> RunResult:
    """Legge i messaggi non ancora elaborati della conversazione e aggiorna i ricordi."""
    from app.usage.service import usage_summary  # evita import circolare

    pending = await _pending_messages(db, conv)
    if not pending or not any(m.role == "user" for m in pending):
        return RunResult()
    if not user.memory_enabled:
        conv.memory_checkpoint_at = pending[-1].created_at
        await db.commit()
        return RunResult()
    if (await usage_summary(db, user.id)).blocked_reason():
        return RunResult(error="Limite di consumi raggiunto: ricordi rimandati")

    batch = pending[-MAX_MESSAGES_PER_RUN:]
    transcript = "\n".join(
        f"{user.display_name.upper() if m.role == 'user' else character_name.upper()}: "
        f"{m.content[:MAX_CHARS_PER_MESSAGE]}"
        for m in batch
    )
    user_text = "\n".join(m.content for m in batch if m.role == "user")
    try:
        related = [m for m, _ in await search(db, user.id, user_text, RELATED_FOR_EXTRACTION)]
    except Exception:
        log.exception("Ricerca dei ricordi correlati non riuscita")
        related = []
    numbered = {i + 1: m for i, m in enumerate(related)}
    existing = "\n".join(f"[{i}] ({m.category}, importanza {m.importance}) {m.content}" for i, m in numbered.items())

    provider = get_memory_provider()
    usage = ChatUsage()
    prompt = [
        ChatMessage("system", EXTRACTION_PROMPT.format(character=character_name, user=user.display_name)),
        ChatMessage(
            "user",
            f"RICORDI ESISTENTI:\n{existing or '(nessuno)'}\n\nNUOVI MESSAGGI:\n{transcript}\n\nRispondi solo con il JSON.",
        ),
    ]
    result = RunResult()
    try:
        actions = parse_actions(await complete(provider, prompt, usage))
    except ProviderError as exc:
        result.error = str(exc)[:300]
        actions = None
    except Exception as exc:
        log.exception("Estrazione dei ricordi non riuscita")
        result.error = f"Risposta non valida dal modello: {exc}"[:300]
        actions = None

    if actions is not None:
        new_memories: list[Memory] = []
        for a in actions:
            op = a.get("op")
            if op == "add":
                category = a.get("category") if a.get("category") in CATEGORIES else "fact"
                content = _clean_content(a.get("content"))
                if not content:
                    continue
                m = Memory(
                    owner_id=user.id,
                    category=category,
                    content=content,
                    importance=_importance(a.get("importance")),
                    source="auto",
                    conversation_id=conv.id,
                    expires_at=_expires(a, category),
                )
                db.add(m)
                new_memories.append(m)
                result.added += 1
            elif op in ("update", "archive"):
                target = numbered.get(a.get("id")) if isinstance(a.get("id"), int) else None
                if target is None:
                    continue
                if op == "archive":
                    target.status = "archived"
                    result.archived += 1
                else:
                    content = _clean_content(a.get("content"))
                    if content:
                        target.content = content
                        new_memories.append(target)
                    if "importance" in a:
                        target.importance = _importance(a.get("importance"), target.importance)
                    if a.get("category") in CATEGORIES:
                        target.category = a["category"]
                        target.expires_at = _expires(a, target.category)
                    target.updated_at = utcnow()
                    result.updated += 1
        if new_memories:
            model_id, vectors = await embed_texts([m.content for m in new_memories])
            for m, v in zip(new_memories, vectors, strict=True):
                m.embedding, m.embedding_model = v, model_id
        # Il punto di arrivo avanza solo se l'estrazione è riuscita: altrimenti si riprova la prossima volta
        conv.memory_checkpoint_at = batch[-1].created_at

    db.add(
        MemoryRun(
            owner_id=user.id,
            conversation_id=conv.id,
            model_id=provider.info.id,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=estimate_cost(provider.info, usage.input_tokens, usage.output_tokens),
            added=result.added,
            updated=result.updated,
            archived=result.archived,
            error=result.error,
        )
    )
    await db.commit()
    return result


# ---------------------------------------------------------------------------- esecuzione in sottofondo

_running: set[uuid.UUID] = set()
_tasks: set[asyncio.Task] = set()


async def run_extraction(user_id: uuid.UUID, conversation_id: uuid.UUID, character_name: str) -> RunResult | None:
    """Estrazione con una sessione propria; mai due volte in parallelo sulla stessa conversazione."""
    if conversation_id in _running:
        return None
    _running.add(conversation_id)
    try:
        async with SessionLocal() as db:
            user = await db.get(User, user_id)
            conv = await db.get(Conversation, conversation_id)
            if user is None or conv is None:
                return None
            return await extract_from_conversation(db, user, conv, character_name)
    except Exception:
        log.exception("Estrazione dei ricordi fallita")
        return None
    finally:
        _running.discard(conversation_id)


def schedule_extraction(user_id: uuid.UUID, conversation_id: uuid.UUID, character_name: str) -> None:
    task = asyncio.create_task(run_extraction(user_id, conversation_id, character_name))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def wait_for_background() -> None:
    """Attende le estrazioni in corso (usato dai test)."""
    while _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)


async def conversations_with_pending(db: AsyncSession, user_id: uuid.UUID, exclude: uuid.UUID | None = None) -> list[Conversation]:
    convs = list(await db.scalars(select(Conversation).where(Conversation.owner_id == user_id)))
    out = []
    for c in convs:
        if c.id != exclude and await pending_user_messages(db, c) > 0:
            out.append(c)
    return out
