import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.auth.router import router as auth_router
from app.character.router import router as character_router
from app.conversation.router import router as conversation_router
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.images.router import router as images_router
from app.memory.router import router as memory_router
from app.memory.service import reembed_stale
from app.notifications.router import router as notifications_router
from app.notifications.service import scheduler_loop
from app.providers.registry import get_embedding_provider, get_voice_provider
from app.usage.router import router as usage_router
from app.voice.router import router as voice_router

log = logging.getLogger("vgs")


async def _warm_up_memory() -> None:
    """All'avvio carica (e la prima volta scarica) il modello di embedding e aggiorna i vettori dei ricordi
    fatti con un modello diverso. Gira in sottofondo: l'API risponde subito."""
    try:
        await get_embedding_provider().embed(["prova"])
        async with SessionLocal() as db:
            n = await reembed_stale(db)
        log.warning("Memoria pronta (%s)%s", get_embedding_provider().info.model, f", ricalcolati {n} ricordi" if n else "")
    except Exception:
        log.exception("Modello di embedding non disponibile: la ricerca dei ricordi riproverà al prossimo messaggio")


async def _prepare_voice() -> None:
    """Scarica in sottofondo la voce gratuita (circa 400 MB, una volta sola): serve anche da riserva."""
    try:
        await get_voice_provider(get_settings().voice_fallback).prepare()
    except Exception:
        log.exception("Voce gratuita non scaricata: riproverà alla prima chiamata")


@asynccontextmanager
async def lifespan(_: FastAPI):
    tasks = [asyncio.create_task(_warm_up_memory()), asyncio.create_task(scheduler_loop()), asyncio.create_task(_prepare_voice())]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(
    title="Virtual Girlfriend Studio API", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.include_router(auth_router)
app.include_router(character_router)
app.include_router(conversation_router)
app.include_router(usage_router)
app.include_router(memory_router)
app.include_router(images_router)
app.include_router(notifications_router)
app.include_router(voice_router)


@app.get("/api/health", tags=["system"])
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("select 1"))
    return {"status": "ok", "database": "ok"}
