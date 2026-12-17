"""Immagini di Nora (Fase 6): stessa faccia sempre, scena scelta da te.

Il prompt = scena richiesta + identità visiva fissa della scheda; le foto del volto vanno al modello
come riferimento. Le immagini si salvano in VGS_IMAGES_DIR (volume Docker "images").
"""
import re
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.service import current_user
from app.character.schema import DEFAULT_SHEET_FILE, VisualIdentity, load_sheet_file
from app.character.service import get_or_create_character
from app.core.config import get_settings
from app.core.db import get_db
from app.providers.base import ProviderError
from app.providers.images import ImageRequest
from app.providers.registry import get_image_provider

router = APIRouter(prefix="/api/images", tags=["images"])

CHARACTERS_DIR = DEFAULT_SHEET_FILE.parent
_NAME = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{8}\.(png|jpg)$")

# Le scene esplicite non si generano: i provider commerciali non le consentono (content_policy).
_BLOCKED = re.compile(
    r"\b(nud[aoei]|naked|nude|nudity|topless|sex|sesso|porn\w*|erotic\w*|eroti[ck]\w*|nipples?|capezzol\w*|"
    r"genital\w*|lingerie|intimo|seminud\w*|senza vestiti|svestit\w*)\b",
    re.IGNORECASE,
)


class ImageIn(BaseModel):
    scene: str = Field(min_length=3, max_length=600, description="La scena, in italiano o in inglese")
    orientation: str = Field(default="portrait", pattern="^(portrait|square|landscape)$")


class ImageOut(BaseModel):
    name: str
    url: str
    created_at: datetime


_SIZES = {"portrait": (768, 1024), "square": (1024, 1024), "landscape": (1024, 768)}


def _dir() -> Path:
    d = get_settings().images_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _out(p: Path) -> ImageOut:
    return ImageOut(name=p.name, url=f"/api/images/{p.name}", created_at=datetime.fromtimestamp(p.stat().st_mtime))


def build_prompt(identity: VisualIdentity, scene: str, n_refs: int) -> str:
    parts = []
    if n_refs:
        parts.append("The woman in the reference image" + ("s" if n_refs > 1 else "") + ", same face and same identity")
    parts += [identity.prompt.strip(), f"Scene: {scene.strip()}"]
    if identity.style:
        parts.append(identity.style.strip())
    return ". ".join(parts)


def load_references(identity: VisualIdentity, limit: int) -> list[bytes]:
    refs = []
    for rel in identity.reference_images[:limit]:
        p = (CHARACTERS_DIR / rel).resolve()
        if CHARACTERS_DIR.resolve() in p.parents and p.is_file():
            refs.append(p.read_bytes())
    return refs


@router.get("", response_model=list[ImageOut])
async def list_images(_: User = Depends(current_user)):
    files = sorted((p for p in _dir().iterdir() if _NAME.match(p.name)), key=lambda p: p.name, reverse=True)
    return [_out(p) for p in files[:200]]


@router.post("", response_model=ImageOut)
async def create_image(body: ImageIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if _BLOCKED.search(body.scene):
        raise HTTPException(422, "Le immagini restano non esplicite: prova con un'altra scena.")
    s = get_settings()
    now = datetime.now(ZoneInfo(s.timezone))
    today = now.strftime("%Y%m%d")
    if s.daily_image_limit and sum(1 for p in _dir().glob(f"{today}-*")) >= s.daily_image_limit:
        raise HTTPException(429, f"Hai raggiunto il limite di {s.daily_image_limit} immagini per oggi.")

    _, sheet = await get_or_create_character(db, user)
    # Le schede salvate prima della Fase 6 non hanno l'identità visiva: si usa quella predefinita
    identity = sheet.visual_identity or load_sheet_file().visual_identity
    if identity is None:
        raise HTTPException(409, "La scheda non ha un'identità visiva (visual_identity).")

    provider = get_image_provider()
    refs = load_references(identity, provider.info.max_references)
    w, h = _SIZES[body.orientation]
    try:
        data = await provider.generate(ImageRequest(build_prompt(identity, body.scene, len(refs)), w, h, refs))
    except ProviderError as e:
        raise HTTPException(502, str(e)) from e

    ext = "png" if data[:4] == b"\x89PNG" else "jpg"
    path = _dir() / f"{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.{ext}"
    path.write_bytes(data)
    return _out(path)


@router.get("/reference")
async def reference_face(_: User = Depends(current_user)):
    """La foto del volto di riferimento (la prima della scheda predefinita)."""
    vi = load_sheet_file().visual_identity
    for rel in (vi.reference_images if vi else []):
        p = (CHARACTERS_DIR / rel).resolve()
        if CHARACTERS_DIR.resolve() in p.parents and p.is_file():
            return FileResponse(p)
    raise HTTPException(404, "Nessuna foto di riferimento")


@router.get("/{name}")
async def get_image(name: str, _: User = Depends(current_user)):
    p = _dir() / name
    if not _NAME.match(name) or not p.is_file():
        raise HTTPException(404, "Immagine non trovata")
    return FileResponse(p)
