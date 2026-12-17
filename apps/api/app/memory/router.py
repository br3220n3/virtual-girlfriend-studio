import json
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.service import current_user
from app.character.service import get_or_create_character
from app.conversation.models import Conversation
from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.memory import service
from app.memory.models import CATEGORIES, Memory, MemoryRun
from app.providers.registry import get_embedding_provider

router = APIRouter(prefix="/api/memories", tags=["memories"])

Category = Literal["fact", "preference", "episode", "topic", "temporary"]
Status = Literal["active", "archived"]


class MemoryOut(BaseModel):
    id: uuid.UUID
    category: str
    content: str
    importance: int
    status: str
    source: str
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    use_count: int
    similarity: float | None = None


class MemoryIn(BaseModel):
    category: Category = "fact"
    content: str = Field(min_length=3, max_length=500)
    importance: int = Field(default=4, ge=1, le=5)
    expires_at: datetime | None = None


class MemoryPatch(BaseModel):
    category: Category | None = None
    content: str | None = Field(default=None, min_length=3, max_length=500)
    importance: int | None = Field(default=None, ge=1, le=5)
    status: Status | None = None
    expires_at: datetime | None = None
    clear_expiry: bool = False


class MemoryState(BaseModel):
    enabled: bool
    total: int
    active: int
    archived: int
    pending_conversations: int
    extract_every: int
    embedding_model: str
    categories: dict[str, str]
    last_run: dict | None


class SettingsIn(BaseModel):
    enabled: bool


def _out(m: Memory, similarity: float | None = None) -> MemoryOut:
    return MemoryOut(
        id=m.id, category=m.category, content=m.content, importance=m.importance, status=m.status, source=m.source,
        created_at=m.created_at, updated_at=m.updated_at, expires_at=m.expires_at, last_used_at=m.last_used_at,
        use_count=m.use_count, similarity=None if similarity is None else round(similarity, 3),
    )


async def _own(db: AsyncSession, user: User, memory_id: uuid.UUID) -> Memory:
    m = await db.get(Memory, memory_id)
    if m is None or m.owner_id != user.id:
        raise HTTPException(404, "Ricordo non trovato")
    return m


@router.get("/state", response_model=MemoryState)
async def state(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    counts = dict(
        (await db.execute(select(Memory.status, func.count()).where(Memory.owner_id == user.id).group_by(Memory.status))).all()
    )
    last = await db.scalar(select(MemoryRun).where(MemoryRun.owner_id == user.id).order_by(MemoryRun.created_at.desc()).limit(1))
    pending = await service.conversations_with_pending(db, user.id)
    return MemoryState(
        enabled=user.memory_enabled,
        total=sum(counts.values()),
        active=counts.get("active", 0),
        archived=counts.get("archived", 0),
        pending_conversations=len(pending) if user.memory_enabled else 0,
        extract_every=get_settings().memory_extract_every,
        embedding_model=get_embedding_provider().info.model,
        categories=CATEGORIES,
        last_run=None if last is None else {
            "at": last.created_at, "added": last.added, "updated": last.updated, "archived": last.archived,
            "error": last.error, "model_id": last.model_id,
        },
    )


@router.put("/settings", response_model=MemoryState)
async def set_enabled(body: SettingsIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Accende o spegne la memoria. Riaccendendola non vengono letti i messaggi scritti mentre era spenta."""
    if body.enabled and not user.memory_enabled:
        await db.execute(
            update(Conversation).where(Conversation.owner_id == user.id).values(memory_checkpoint_at=utcnow())
        )
    user.memory_enabled = body.enabled
    await db.commit()
    return await state(user, db)


@router.get("", response_model=list[MemoryOut])
async def list_memories(
    q: str | None = Query(default=None, max_length=300, description="Ricerca per significato"),
    category: Category | None = None,
    status: Status | None = None,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if q and q.strip():
        found = await service.search(db, user.id, q.strip(), 30, only_usable=False, min_similarity=0.15)
        return [
            _out(m, sim) for m, sim in found
            if (category is None or m.category == category) and (status is None or m.status == status)
        ]
    stmt = select(Memory).where(Memory.owner_id == user.id)
    if category:
        stmt = stmt.where(Memory.category == category)
    if status:
        stmt = stmt.where(Memory.status == status)
    rows = await db.scalars(stmt.order_by(Memory.importance.desc(), Memory.updated_at.desc()))
    return [_out(m) for m in rows]


@router.post("", response_model=MemoryOut, status_code=201)
async def add_memory(body: MemoryIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    m = Memory(
        owner_id=user.id, category=body.category, content=" ".join(body.content.split()),
        importance=body.importance, source="manual", expires_at=body.expires_at,
    )
    await service.set_embedding(m)
    db.add(m)
    await db.commit()
    return _out(m)


@router.patch("/{memory_id}", response_model=MemoryOut)
async def edit_memory(
    memory_id: uuid.UUID, body: MemoryPatch, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    m = await _own(db, user, memory_id)
    if body.content is not None and body.content.strip() != m.content:
        m.content = " ".join(body.content.split())
        await service.set_embedding(m)
    if body.category is not None:
        m.category = body.category
    if body.importance is not None:
        m.importance = body.importance
    if body.status is not None:
        m.status = body.status
    if body.clear_expiry:
        m.expires_at = None
    elif body.expires_at is not None:
        m.expires_at = body.expires_at
    m.updated_at = utcnow()
    await db.commit()
    return _out(m)


@router.delete("/{memory_id}", status_code=204)
async def delete_memory(memory_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    m = await _own(db, user, memory_id)
    await db.delete(m)
    await db.commit()
    return Response(status_code=204)


@router.delete("", status_code=204)
async def delete_all(
    confirm: Literal["CANCELLA"] = Query(description="Scrivi CANCELLA per confermare"),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cancella definitivamente tutti i ricordi. I messaggi già letti non vengono rielaborati."""
    await db.execute(delete(Memory).where(Memory.owner_id == user.id))
    await db.execute(update(Conversation).where(Conversation.owner_id == user.id).values(memory_checkpoint_at=utcnow()))
    await db.commit()
    return Response(status_code=204)


@router.post("/extract")
async def extract_now(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Elabora subito i messaggi non ancora letti di tutte le conversazioni."""
    if not user.memory_enabled:
        raise HTTPException(409, "La memoria è spenta")
    _, sheet = await get_or_create_character(db, user)
    total = {"added": 0, "updated": 0, "archived": 0, "errors": []}
    for conv in await service.conversations_with_pending(db, user.id):
        r = await service.run_extraction(user.id, conv.id, sheet.name)
        if r is None:
            continue
        total["added"] += r.added
        total["updated"] += r.updated
        total["archived"] += r.archived
        if r.error:
            total["errors"].append(r.error)
    return total


@router.get("/export")
async def export(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(select(Memory).where(Memory.owner_id == user.id).order_by(Memory.created_at))
    data = [_out(m).model_dump(mode="json", exclude={"similarity"}) for m in rows]
    return Response(
        content=json.dumps({"memories": data}, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="ricordi.json"'},
    )
