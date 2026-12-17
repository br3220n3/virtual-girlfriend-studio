from fastapi import FastAPI
from sqlalchemy import text

from app.auth.router import router as auth_router
from app.character.router import router as character_router
from app.conversation.router import router as conversation_router
from app.core.db import engine
from app.usage.router import router as usage_router

app = FastAPI(title="Virtual Girlfriend Studio API", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")

app.include_router(auth_router)
app.include_router(character_router)
app.include_router(conversation_router)
app.include_router(usage_router)


@app.get("/api/health", tags=["system"])
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("select 1"))
    return {"status": "ok", "database": "ok"}
