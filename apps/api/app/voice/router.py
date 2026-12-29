"""Chiamata a voce con Nora: trascrive quello che dici e legge le sue risposte.

La conversazione passa dagli stessi messaggi della chat (con `voice: true`), quindi resta nello
storico e nei ricordi. Gli audio non vengono salvati: né il tuo né il suo.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.auth.models import User
from app.auth.service import current_user
from app.core.config import get_settings
from app.providers.base import ProviderError
from app.providers.registry import get_transcriber, get_voice_provider, load_voices
from app.voice.service import clean_for_speech, drop_hallucinations, speak

router = APIRouter(prefix="/api/voice", tags=["voice"])

# Circa un minuto di WAV mono 16 kHz
MAX_AUDIO_BYTES = 2_000_000


class VoiceOut(BaseModel):
    id: str
    label: str
    free: bool
    available: bool


class VoiceState(BaseModel):
    default: str
    voices: list[VoiceOut]


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    voice: str | None = Field(default=None, max_length=40)


@router.get("", response_model=VoiceState)
async def voice_state(_: User = Depends(current_user)):
    return VoiceState(
        default=get_settings().voice,
        voices=[
            VoiceOut(id=v.id, label=v.label, free=v.free, available=get_voice_provider(v.id).available())
            for v in load_voices().values()
            if v.adapter != "mock" or v.id == get_settings().voice
        ],
    )


@router.post("/transcribe")
async def transcribe(request: Request, _: User = Depends(current_user)) -> dict[str, str]:
    audio = bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "Messaggio vocale troppo lungo: massimo un minuto.")
    if audio[:4] != b"RIFF":
        raise HTTPException(422, "Serve un audio WAV.")
    try:
        return {"text": drop_hallucinations(await get_transcriber().transcribe(bytes(audio)))}
    except ProviderError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/speak")
async def speak_text(body: SpeakIn, _: User = Depends(current_user)):
    text = clean_for_speech(body.text)
    if not has_words(text):
        return Response(status_code=204)  # solo emoji o punteggiatura: niente da dire
    try:
        audio, used = await speak(text, body.voice)
    except ProviderError as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(audio.data, media_type=audio.media_type, headers={"Cache-Control": "no-store", "X-Nora-Voice": used})


def has_words(text: str) -> bool:
    return any(c.isalnum() for c in text)
