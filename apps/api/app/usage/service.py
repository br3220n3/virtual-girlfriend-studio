"""Controllo consumi: quanti messaggi e quanti dollari sono stati spesi oggi e nel mese.

I conti si fanno sulle risposte salvate (tabella messages) più le estrazioni dei ricordi (memory_runs).
Giorno e mese seguono il fuso orario impostato in VGS_TIMEZONE (default Europe/Rome).
"""
import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.conversation.models import Conversation, Message
from app.core.config import get_settings
from app.memory.models import MemoryRun


@dataclass
class UsageSummary:
    messages_today: int
    cost_today_usd: float
    cost_month_usd: float
    daily_message_limit: int
    daily_budget_usd: float
    monthly_budget_usd: float

    def blocked_reason(self) -> str | None:
        """Messaggio per l'utente se un limite è stato raggiunto, altrimenti None."""
        if self.daily_message_limit and self.messages_today >= self.daily_message_limit:
            return f"Hai raggiunto il limite di {self.daily_message_limit} messaggi per oggi. Ci sentiamo domani!"
        if self.daily_budget_usd and self.cost_today_usd >= self.daily_budget_usd:
            return f"Budget giornaliero di {self.daily_budget_usd:.2f} $ esaurito. Si riparte domani."
        if self.monthly_budget_usd and self.cost_month_usd >= self.monthly_budget_usd:
            return f"Budget mensile di {self.monthly_budget_usd:.2f} $ esaurito. Puoi alzarlo nel file .env."
        return None


def _period_starts(now: datetime | None = None) -> tuple[datetime, datetime]:
    tz = ZoneInfo(get_settings().timezone)
    local = (now or datetime.now(tz)).astimezone(tz)
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return day, day.replace(day=1)


async def usage_summary(db: AsyncSession, user_id: uuid.UUID) -> UsageSummary:
    s = get_settings()
    day_start, month_start = _period_starts()
    base = (
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.owner_id == user_id, Message.role == "assistant")
    )
    sub_day = base.where(Message.created_at >= day_start).subquery()
    sub_month = base.where(Message.created_at >= month_start).subquery()
    count_today, cost_today = (
        await db.execute(select(func.count(), func.coalesce(func.sum(sub_day.c.cost_usd), 0)).select_from(sub_day))
    ).one()
    cost_month = await db.scalar(select(func.coalesce(func.sum(sub_month.c.cost_usd), 0)).select_from(sub_month))

    def memory_cost(since):
        return select(func.coalesce(func.sum(MemoryRun.cost_usd), 0)).where(
            MemoryRun.owner_id == user_id, MemoryRun.created_at >= since
        )

    cost_today = float(cost_today) + float(await db.scalar(memory_cost(day_start)) or 0)
    cost_month = float(cost_month or 0) + float(await db.scalar(memory_cost(month_start)) or 0)
    return UsageSummary(
        messages_today=int(count_today),
        cost_today_usd=float(cost_today),
        cost_month_usd=float(cost_month or 0),
        daily_message_limit=s.daily_message_limit,
        daily_budget_usd=s.daily_budget_usd,
        monthly_budget_usd=s.monthly_budget_usd,
    )
