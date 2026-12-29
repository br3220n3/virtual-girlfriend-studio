"""Voce: chiamata end-to-end con provider finti, adapter ElevenLabs e Groq con server finti."""
import httpx
import pytest

from app.core.config import get_settings
from app.providers.base import ProviderError
from app.providers.registry import get_voice_provider, load_transcribers, load_voices
from app.providers.voice import ElevenLabsVoiceProvider, OpenAICompatTranscriber, wav_bytes
from app.voice import service
from app.voice.service import clean_for_speech, drop_hallucinations

WAV = wav_bytes(b"\0\0" * 1600, 16000)


@pytest.fixture(autouse=True)
def mock_voice(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "voice", "mock-voice")
    monkeypatch.setattr(s, "voice_fallback", "mock-voice")
    monkeypatch.setattr(s, "transcriber", "mock-transcriber")
    monkeypatch.delenv("VGS_ELEVENLABS_API_KEY", raising=False)
    service._paused_until.clear()


def test_defaults_exist():
    from app.core.config import Settings

    fields = Settings.model_fields
    assert fields["voice"].default in load_voices()
    assert load_voices()[fields["voice_fallback"].default].free
    assert fields["transcriber"].default in load_transcribers()


def test_clean_for_speech():
    assert clean_for_speech("*sorride* Ciao **amore** 😏❤️ guarda [qui](https://x.it)") == "Ciao amore guarda qui"
    assert clean_for_speech("Costa 3 * 2 euro") == "Costa 3 2 euro"
    assert clean_for_speech("🙂") == ""


def test_whisper_hallucinations_are_dropped():
    assert drop_hallucinations("Sottotitoli creati dalla comunità Amara.org") == ""
    assert drop_hallucinations("Ciao, come stai?") == "Ciao, come stai?"


async def test_voice_needs_login(client):
    assert (await client.get("/api/voice")).status_code == 401
    assert (await client.post("/api/voice/speak", json={"text": "ciao"})).status_code == 401
    assert (await client.post("/api/voice/transcribe", content=WAV)).status_code == 401


async def test_transcribe_and_speak(logged):
    r = await logged.post("/api/voice/transcribe", content=WAV)
    assert r.json() == {"text": "Ciao Nora, mi senti?"}
    assert (await logged.post("/api/voice/transcribe", content=b"non audio")).status_code == 422
    assert (await logged.post("/api/voice/transcribe", content=WAV + b"\0" * 2_000_000)).status_code == 413

    r = await logged.post("/api/voice/speak", json={"text": "Ti sento benissimo."})
    assert r.status_code == 200 and r.content[:4] == b"RIFF" and r.headers["x-nora-voice"] == "mock-voice"
    assert (await logged.post("/api/voice/speak", json={"text": "❤️"})).status_code == 204


async def test_falls_back_without_key_and_pauses_after_error(logged, monkeypatch):
    assert not get_voice_provider("aida").available()
    r = await logged.post("/api/voice/speak", json={"text": "Ciao", "voice": "aida"})
    assert r.headers["x-nora-voice"] == "mock-voice"

    monkeypatch.setenv("VGS_ELEVENLABS_API_KEY", "chiave")
    calls = []

    async def broken(self, text):
        calls.append(text)
        raise ProviderError("Crediti di ElevenLabs finiti.")

    monkeypatch.setattr(ElevenLabsVoiceProvider, "speak", broken)
    for _ in range(3):
        r = await logged.post("/api/voice/speak", json={"text": "Ciao", "voice": "aida"})
        assert r.status_code == 200 and r.headers["x-nora-voice"] == "mock-voice"
    assert len(calls) == 1  # dopo il primo errore non si riprova a ogni frase


async def test_call_messages_get_phone_rules(logged, monkeypatch):
    from app.providers.mock import MockProvider

    prompts = []
    original = MockProvider.stream

    def spy(self, messages, usage):
        if "Come scrivi" in messages[0].content:  # non le estrazioni dei ricordi in sottofondo
            prompts.append(messages[0].content)
        return original(self, messages, usage)

    monkeypatch.setattr(MockProvider, "stream", spy)
    conv = (await logged.post("/api/conversations")).json()["id"]
    for voice in (True, False):
        r = await logged.post(f"/api/conversations/{conv}/messages", json={"content": "Ciao", "voice": voice})
        assert "event: done" in r.text
    assert "siete al telefono" in prompts[0] and "siete al telefono" not in prompts[1]


async def test_elevenlabs_request_and_errors(monkeypatch):
    monkeypatch.setenv("VGS_ELEVENLABS_API_KEY", "chiave-segreta")
    info = load_voices()["aida"]
    seen = {}

    def ok(request: httpx.Request) -> httpx.Response:
        seen.update(url=str(request.url), key=request.headers["xi-api-key"], body=request.content.decode())
        return httpx.Response(200, content=b"ID3audio")

    audio = await ElevenLabsVoiceProvider(info, httpx.MockTransport(ok)).speak("Ciao")
    assert audio.data == b"ID3audio" and audio.media_type == "audio/mpeg"
    assert f"/v1/text-to-speech/{info.voice}" in seen["url"] and seen["key"] == "chiave-segreta"
    assert "eleven_flash_v2_5" in seen["body"]

    quota = httpx.MockTransport(lambda _: httpx.Response(401, json={"detail": {"status": "quota_exceeded"}}))
    with pytest.raises(ProviderError, match="Crediti"):
        await ElevenLabsVoiceProvider(info, quota).speak("Ciao")


async def test_groq_transcription(monkeypatch):
    monkeypatch.setenv("VGS_GROQ_API_KEY", "chiave")
    info = load_transcribers()["groq-whisper"]
    seen = {}

    def ok(request: httpx.Request) -> httpx.Response:
        seen.update(url=str(request.url), body=request.content)
        return httpx.Response(200, json={"text": " Ciao Nora. "})

    assert await OpenAICompatTranscriber(info, httpx.MockTransport(ok)).transcribe(WAV) == "Ciao Nora."
    assert seen["url"].endswith("/audio/transcriptions") and b"whisper-large-v3-turbo" in seen["body"]

    limit = httpx.MockTransport(lambda _: httpx.Response(429))
    with pytest.raises(ProviderError, match="Limite"):
        await OpenAICompatTranscriber(info, limit).transcribe(WAV)
