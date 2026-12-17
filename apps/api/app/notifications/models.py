import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, utcnow

# Tipi di messaggio spontaneo, con l'etichetta mostrata nelle impostazioni
KINDS = {
    "buongiorno": "Buongiorno",
    "giorno": "Un pensiero durante il giorno",
    "sera": "Pensiero della sera",
    "ricordo": "Richiamo a cose di cui avete parlato",
}


class SpontaneousSettings(Base):
    """Regole dei messaggi spontanei di un utente. Orari in minuti dalla mezzanotte, ora locale (VGS_TIMEZONE)."""

    __tablename__ = "spontaneous_settings"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    per_day: Mapped[int] = mapped_column(Integer, default=2)
    # Giorni consentiti: cifre 0-6, 0 = lunedì
    days: Mapped[str] = mapped_column(String(7), default="0123456")
    window_start: Mapped[int] = mapped_column(Integer, default=8 * 60 + 30)
    window_end: Mapped[int] = mapped_column(Integer, default=22 * 60 + 30)
    # Pausa dentro la fascia (es. le ore di lavoro). Nulla = nessuna pausa.
    quiet_start: Mapped[int | None] = mapped_column(Integer)
    quiet_end: Mapped[int | None] = mapped_column(Integer)
    kinds: Mapped[list[str]] = mapped_column(JSON, default=lambda: list(KINDS))
    # Notifica senza suono né vibrazione: il messaggio arriva lo stesso in chat
    silent: Mapped[bool] = mapped_column(Boolean, default=False)
    # Prossimo messaggio pianificato (UTC). Nullo = da ricalcolare.
    next_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PushSubscription(TimestampMixin, Base):
    """Un dispositivo (browser o PWA installata) iscritto alle notifiche."""

    __tablename__ = "push_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ServerKey(Base):
    """Chiavi generate dal server alla prima occorrenza (es. VAPID). Stanno nel database: si salvano col backup."""

    __tablename__ = "server_keys"

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
