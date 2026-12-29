"""Voce di Nora: sintesi (testo → audio) e trascrizione (audio → testo).

Sintesi:
- elevenlabs: la più naturale, usa i crediti del piano ElevenLabs (chiave nel .env).
- supertonic: modello open source eseguito nel container (ONNX, CPU), gratis e senza limiti.
  Al primo uso scarica circa 400 MB da Hugging Face nel volume `models`.
- mock: un suono finto, per i test.
Trascrizione:
- openai_compatible: endpoint /audio/transcriptions (Groq, whisper-large-v3-turbo).
- mock: frase fissa, per i test.
"""
import asyncio
import io
import logging
import os
import threading
import wave
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.providers.base import ProviderError

log = logging.getLogger(__name__)


@dataclass
class VoiceInfo:
    """Una voce `voices` di providers.yaml."""

    id: str
    label: str
    adapter: str
    model: str
    voice: str
    free: bool = True
    options: dict = field(default_factory=dict)


@dataclass
class TranscriberInfo:
    """Una voce `transcribers` di providers.yaml."""

    id: str
    adapter: str
    model: str
    options: dict = field(default_factory=dict)


@dataclass
class Audio:
    data: bytes
    media_type: str


class VoiceProvider(Protocol):
    info: VoiceInfo

    def available(self) -> bool: ...

    async def prepare(self) -> None:
        """Scarica in anticipo ciò che serve, così la prima frase non aspetta."""
        ...

    async def speak(self, text: str) -> Audio: ...


class Transcriber(Protocol):
    info: TranscriberInfo

    async def transcribe(self, wav: bytes) -> str: ...


def wav_bytes(pcm16: bytes, rate: int) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm16)
    return out.getvalue()


class MockVoiceProvider:
    def __init__(self, info: VoiceInfo) -> None:
        self.info = info

    def available(self) -> bool:
        return True

    async def prepare(self) -> None:
        return None

    async def speak(self, text: str) -> Audio:
        # Un ronzio lungo quanto la frase: basta a provare la chiamata senza modelli
        rate, period = 16000, 80
        samples = min(len(text), 200) * 800
        pcm = b"".join((3000 if (i // (period // 2)) % 2 else -3000).to_bytes(2, "little", signed=True) for i in range(samples))
        return Audio(wav_bytes(pcm, rate), "audio/wav")


class ElevenLabsVoiceProvider:
    def __init__(self, info: VoiceInfo, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.info = info
        self._transport = transport

    def _key(self) -> str:
        return os.environ.get(self.info.options.get("api_key_env", "VGS_ELEVENLABS_API_KEY"), "").strip()

    def available(self) -> bool:
        return bool(self._key())

    async def prepare(self) -> None:
        return None

    async def speak(self, text: str) -> Audio:
        if not self.available():
            raise ProviderError("Manca la chiave di ElevenLabs nel file .env.")
        o = self.info.options
        body: dict = {"text": text, "model_id": self.info.model, "language_code": "it"}
        if o.get("voice_settings"):
            body["voice_settings"] = o["voice_settings"]
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5), transport=self._transport) as client:
                r = await client.post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{self.info.voice}",
                    params={"output_format": o.get("output_format", "mp3_44100_128")},
                    headers={"xi-api-key": self._key()},
                    json=body,
                )
        except httpx.HTTPError as exc:
            raise ProviderError("Non riesco a raggiungere ElevenLabs.") from exc
        if r.status_code != 200:
            log.warning("ElevenLabs ha risposto %s: %s", r.status_code, r.text[:300])
            if "quota_exceeded" in r.text:
                raise ProviderError("Crediti di ElevenLabs finiti.")
            if r.status_code in (401, 403):
                raise ProviderError("La chiave di ElevenLabs non è valida o non ha il permesso Text to Speech.")
            raise ProviderError(f"ElevenLabs non risponde (errore {r.status_code}).")
        return Audio(r.content, "audio/mpeg")


class SupertonicVoiceProvider:
    # Un solo modello in memoria per tutte le voci, e una frase alla volta: usa già più core
    _lock = threading.Lock()
    _tts = None

    def __init__(self, info: VoiceInfo) -> None:
        self.info = info

    def available(self) -> bool:
        return True

    def _model_dir(self):
        return get_settings().models_dir / self.info.model

    def _download(self) -> None:
        with SupertonicVoiceProvider._lock:
            from supertonic.loader import download_model, has_all_onnx_modules

            if not has_all_onnx_modules(self._model_dir()):
                download_model(self._model_dir(), self.info.model)

    async def prepare(self) -> None:
        await asyncio.to_thread(self._download)

    def _speak_sync(self, text: str) -> Audio:
        import numpy as np

        cls = SupertonicVoiceProvider
        with cls._lock:
            if cls._tts is None:
                from supertonic import TTS  # import lento: solo quando serve

                cls._tts = TTS(model=self.info.model, model_dir=self._model_dir())
            tts = cls._tts
            _, unsupported = tts.model.text_processor.validate_text(text)
            for ch in unsupported:
                text = text.replace(ch, " ")
            if not text.strip():
                raise ProviderError("Non c'è niente da leggere.")
            o = self.info.options
            wav, _ = tts.synthesize(
                text, tts.get_voice_style(self.info.voice), lang="it",
                total_steps=int(o.get("steps", 8)), speed=float(o.get("speed", 1.0)),
            )
        pcm = (np.clip(wav.squeeze(), -1, 1) * 32767).astype("<i2").tobytes()
        return Audio(wav_bytes(pcm, tts.sample_rate), "audio/wav")

    async def speak(self, text: str) -> Audio:
        try:
            return await asyncio.to_thread(self._speak_sync, text)
        except ProviderError:
            raise
        except Exception as exc:
            log.exception("Voce locale non riuscita")
            raise ProviderError("La voce gratuita non è pronta (la prima volta scarica circa 400 MB). Riprova tra poco.") from exc


class MockTranscriber:
    def __init__(self, info: TranscriberInfo) -> None:
        self.info = info

    async def transcribe(self, wav: bytes) -> str:
        return "Ciao Nora, mi senti?"


class OpenAICompatTranscriber:
    def __init__(self, info: TranscriberInfo, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.info = info
        self._transport = transport

    async def transcribe(self, wav: bytes) -> str:
        o = self.info.options
        name = o.get("provider_name", self.info.id)
        key = os.environ.get(o.get("api_key_env", ""), "").strip()
        if not key:
            raise ProviderError(f"Per ascoltarti serve la chiave di {name}: imposta {o.get('api_key_env')} nel file .env.")
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=5), transport=self._transport) as client:
                r = await client.post(
                    f"{str(o['base_url']).rstrip('/')}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {key}"},
                    files={"file": ("voce.wav", wav, "audio/wav")},
                    data={"model": self.info.model, "language": "it", "response_format": "json", "temperature": "0"},
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Non riesco a raggiungere {name} per la trascrizione.") from exc
        if r.status_code == 429:
            raise ProviderError(f"Limite gratuito di {name} raggiunto per l'ascolto. Riprova tra poco o scrivimi in chat.")
        if r.status_code in (401, 403):
            raise ProviderError(f"La chiave di {name} non è valida per la trascrizione. Controlla il file .env.")
        if r.status_code != 200:
            log.warning("%s trascrizione %s: %s", name, r.status_code, r.text[:300])
            raise ProviderError(f"{name} non è riuscito a trascrivere (errore {r.status_code}).")
        return str(r.json().get("text", "")).strip()


VOICE_ADAPTERS = {"mock": MockVoiceProvider, "elevenlabs": ElevenLabsVoiceProvider, "supertonic": SupertonicVoiceProvider}
TRANSCRIBER_ADAPTERS = {"mock": MockTranscriber, "openai_compatible": OpenAICompatTranscriber}
