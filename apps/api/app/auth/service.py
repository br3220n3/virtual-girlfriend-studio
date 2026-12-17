from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User, UserSession
from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.security import hash_password, hash_token, new_session_token, verify_password


async def create_user(db: AsyncSession, username: str, display_name: str, password: str) -> User:
    user = User(username=username.lower(), display_name=display_name, password_hash=hash_password(password))
    db.add(user)
    await db.commit()
    return user


async def set_password(db: AsyncSession, username: str, password: str) -> bool:
    """Cambia la password e chiude tutte le sessioni dell'utente. False se l'utente non esiste."""
    user = await db.scalar(select(User).where(User.username == username.lower()))
    if user is None:
        return False
    user.password_hash = hash_password(password)
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    await db.commit()
    return True


async def authenticate(db: AsyncSession, username: str, password: str) -> User | None:
    user = await db.scalar(select(User).where(User.username == username.lower()))
    if user is None:
        # Verifica comunque un hash per non rivelare, dai tempi, se l'utente esiste.
        verify_password(_DUMMY_HASH, password)
        return None
    return user if verify_password(user.password_hash, password) else None


async def open_session(db: AsyncSession, user: User, user_agent: str | None) -> str:
    token = new_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(days=get_settings().session_ttl_days),
            user_agent=(user_agent or "")[:300],
        )
    )
    await db.commit()
    return token


async def close_session(db: AsyncSession, token: str) -> None:
    await db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
    await db.commit()


async def current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    """Dipendenza FastAPI: restituisce l'utente loggato o risponde 401."""
    token = request.cookies.get(get_settings().session_cookie_name)
    if token:
        row = await db.execute(
            select(User, UserSession)
            .join(UserSession, UserSession.user_id == User.id)
            .where(UserSession.token_hash == hash_token(token))
        )
        found = row.first()
        if found and found.UserSession.expires_at > utcnow():
            return found.User
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Non autenticato")


class LoginLimiter:
    """Limite in memoria sui login falliti: per IP e in totale (contro chi prova da molti IP insieme).
    Basta per un solo server. Chi ha già una sessione aperta non ne risente."""

    _ALL = "*"

    def __init__(self) -> None:
        self._failures: dict[str, deque[datetime]] = defaultdict(deque)

    def _window(self) -> timedelta:
        return timedelta(minutes=get_settings().login_window_minutes)

    def blocked(self, ip: str) -> bool:
        s = get_settings()
        return self._count(ip) >= s.login_max_failures or self._count(self._ALL) >= s.login_max_failures_total

    def _count(self, key: str) -> int:
        q = self._failures.get(key)
        if q is None:
            return 0
        cutoff = datetime.now(timezone.utc) - self._window()
        while q and q[0] < cutoff:
            q.popleft()
        if not q:
            del self._failures[key]
        return len(q)

    def fail(self, ip: str) -> None:
        now = datetime.now(timezone.utc)
        self._failures[ip].append(now)
        self._failures[self._ALL].append(now)

    def reset(self, ip: str) -> None:
        self._failures.pop(ip, None)


login_limiter = LoginLimiter()
_DUMMY_HASH = hash_password("password-fittizia-per-tempi-costanti")
