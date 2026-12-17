"""Immagini di Nora (Fase 6): stessa faccia sempre, scena scelta da te.

Il prompt = scena richiesta + identità visiva fissa della scheda; le foto del volto vanno al modello
come riferimento. Le immagini si salvano in VGS_IMAGES_DIR (volume Docker "images").
"""
import re
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.service import current_user
from app.character.schema import load_sheet_file
from app.character.service import get_or_create_character
from app.core.db import get_db
from app.images.service import CHARACTERS_DIR, ImageError, generate_image, images_dir

router = APIRouter(prefix="/api/images", tags=["images"])

_NAME = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{8}(-l)?\.(png|jpg)$")


class ImageIn(BaseModel):
    scene: str = Field(min_length=3, max_length=600, description="La scena, in italiano o in inglese")
    orientation: str = Field(default="portrait", pattern="^(portrait|square|landscape)$")
    # auto = selfie, salvo che la scena dica altro
    shot: str = Field(default="auto", pattern="^(auto|selfie|mirror|outfit|friend|pro)$")


class ImageOut(BaseModel):
    name: str
    url: str
    created_at: datetime


def _out(p: Path) -> ImageOut:
    return ImageOut(name=p.name, url=f"/api/images/{p.name}", created_at=datetime.fromtimestamp(p.stat().st_mtime))


@router.get("", response_model=list[ImageOut])
async def list_images(_: User = Depends(current_user)):
    files = sorted((p for p in images_dir().iterdir() if _NAME.match(p.name)), key=lambda p: p.name, reverse=True)
    return [_out(p) for p in files[:200]]


@router.post("", response_model=ImageOut)
async def create_image(body: ImageIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    _, sheet = await get_or_create_character(db, user)
    try:
        return _out(await generate_image(sheet, body.scene, body.orientation, body.shot))
    except ImageError as e:
        raise HTTPException(e.status, str(e)) from e


@router.get("/reference")
async def reference_face(_: User = Depends(current_user)):
    """La foto del volto di riferimento (la prima della scheda predefinita)."""
    vi = load_sheet_file().visual_identity
    for rel in (vi.reference_images if vi else []):
        p = (CHARACTERS_DIR / rel).resolve()
        if CHARACTERS_DIR.resolve() in p.parents and p.is_file():
            return FileResponse(p)
    raise HTTPException(404, "Nessuna foto di riferimento")


_CLIP = re.compile(r"^[a-z0-9-]{1,40}\.mp4$")


def _clips_dir() -> Path | None:
    """Le clip animate stanno in clips/ accanto alla foto di riferimento (es. characters/nora/clips)."""
    vi = load_sheet_file().visual_identity
    for rel in (vi.reference_images if vi else []):
        d = (CHARACTERS_DIR / rel).resolve().parent / "clips"
        if CHARACTERS_DIR.resolve() in d.parents and d.is_dir():
            return d
    return None


class ClipOut(BaseModel):
    name: str
    url: str


@router.get("/clips", response_model=list[ClipOut])
async def list_clips(_: User = Depends(current_user)):
    """Ritratto animato: brevi clip del volto (sorriso, occhiolino...), generate una volta sola."""
    d = _clips_dir()
    if not d:
        return []
    return [ClipOut(name=p.stem, url=f"/api/images/clips/{p.name}") for p in sorted(d.iterdir()) if _CLIP.match(p.name)]


@router.get("/clips/{name}")
async def get_clip(name: str, _: User = Depends(current_user)):
    d = _clips_dir()
    if not d or not _CLIP.match(name) or not (d / name).is_file():
        raise HTTPException(404, "Clip non trovata")
    return FileResponse(d / name, media_type="video/mp4", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/{name}")
async def get_image(name: str, _: User = Depends(current_user)):
    p = images_dir() / name
    if not _NAME.match(name) or not p.is_file():
        raise HTTPException(404, "Immagine non trovata")
    # Il nome cambia a ogni foto: il telefono può tenerla, le cache intermedie no
    return FileResponse(p, headers={"Cache-Control": "private, max-age=604800"})
