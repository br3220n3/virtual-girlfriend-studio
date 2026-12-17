from ipaddress import ip_address, ip_network

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.service import authenticate, close_session, current_user, login_limiter, open_session
from app.core.config import get_settings
from app.core.db import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    username: str
    display_name: str


def _client_ip(request: Request) -> str:
    # Dietro Caddy l'IP reale arriva in X-Forwarded-For (Caddy lo riscrive: il visitatore non può falsificarlo).
    fwd = request.headers.get("x-forwarded-for")
    raw = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")
    try:
        ip = ip_address(raw)
    except ValueError:
        return raw
    # Una linea IPv6 ha miliardi di indirizzi (/64): contano come uno solo, altrimenti il limite si aggira.
    return str(ip_network((ip, 64), strict=False)) if ip.version == 6 else raw


@router.post("/login", response_model=UserOut)
async def login(body: LoginIn, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    ip = _client_ip(request)
    if login_limiter.blocked(ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Troppi tentativi, riprova più tardi")
    user = await authenticate(db, body.username, body.password)
    if user is None:
        login_limiter.fail(ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenziali non valide")
    login_limiter.reset(ip)
    token = await open_session(db, user, request.headers.get("user-agent"))
    s = get_settings()
    response.set_cookie(
        s.session_cookie_name,
        token,
        max_age=s.session_ttl_days * 86400,
        httponly=True,
        # Dal tunnel HTTPS il cookie è sempre Secure, anche se in locale si usa http://localhost
        secure=s.cookie_secure or request.headers.get("x-forwarded-proto") == "https",
        samesite="strict",
        path="/",
    )
    return UserOut(username=user.username, display_name=user.display_name)


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    s = get_settings()
    token = request.cookies.get(s.session_cookie_name)
    if token:
        await close_session(db, token)
    response.delete_cookie(s.session_cookie_name, path="/")


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(current_user)):
    return UserOut(username=user.username, display_name=user.display_name)
