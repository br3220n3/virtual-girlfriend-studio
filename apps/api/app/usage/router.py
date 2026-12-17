from dataclasses import asdict

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.service import current_user
from app.core.db import get_db
from app.providers.registry import get_chat_provider
from app.usage.service import usage_summary

router = APIRouter(prefix="/api/usage", tags=["usage"])


@router.get("")
async def get_usage(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Consumi di oggi e del mese, limiti configurati e modello attivo."""
    summary = await usage_summary(db, user.id)
    info = get_chat_provider().info
    return {
        **asdict(summary),
        "model": {"id": info.id, "name": info.model, "content_policy": info.content_policy,
                  "provider": info.options.get("provider_name", ""), "mock": info.adapter == "mock",
                  "free": info.price_in_per_mtok == 0 and info.price_out_per_mtok == 0},
    }
