"""Legge providers.yaml e crea il provider richiesto. Cambiare modello = cambiare configurazione."""
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.providers.base import ChatProvider, EmbeddingInfo, EmbeddingProvider, ModelInfo
from app.providers.images import IMAGE_ADAPTERS, ImageInfo, ImageProvider
from app.providers.embeddings import FastEmbedProvider, HashEmbeddingProvider
from app.providers.mock import MockProvider
from app.providers.openai_compat import OpenAICompatProvider
from app.providers.voice import (
    TRANSCRIBER_ADAPTERS,
    VOICE_ADAPTERS,
    Transcriber,
    TranscriberInfo,
    VoiceInfo,
    VoiceProvider,
)

ADAPTERS = {
    "mock": MockProvider,
    "openai_compatible": OpenAICompatProvider,
}


EMBEDDING_ADAPTERS = {
    "local": FastEmbedProvider,
    "hash": HashEmbeddingProvider,
}


def _read(path: Path | None) -> dict:
    return yaml.safe_load((path or get_settings().providers_file).read_text(encoding="utf-8")) or {}


@lru_cache
def load_models(path: Path | None = None) -> dict[str, ModelInfo]:
    return {m["id"]: ModelInfo(**m) for m in _read(path).get("chat_models", [])}


@lru_cache
def load_embedding_models(path: Path | None = None) -> dict[str, EmbeddingInfo]:
    return {m["id"]: EmbeddingInfo(**m) for m in _read(path).get("embedding_models", [])}


def get_chat_provider(model_id: str | None = None) -> ChatProvider:
    models = load_models()
    model_id = model_id or get_settings().chat_model
    if model_id not in models:
        raise ValueError(f"Modello '{model_id}' non presente in providers.yaml")
    info = models[model_id]
    if info.adapter not in ADAPTERS:
        raise ValueError(f"Adapter '{info.adapter}' non disponibile")
    return ADAPTERS[info.adapter](info)


def estimate_cost(info: ModelInfo, input_tokens: int, output_tokens: int) -> float:
    return (input_tokens * info.price_in_per_mtok + output_tokens * info.price_out_per_mtok) / 1_000_000


_embedders: dict[str, EmbeddingProvider] = {}


def get_embedding_provider(model_id: str | None = None) -> EmbeddingProvider:
    """Un'istanza per modello, riusata: il modello locale si carica in memoria una volta sola."""
    model_id = model_id or get_settings().embedding_model
    if model_id not in _embedders:
        models = load_embedding_models()
        if model_id not in models:
            raise ValueError(f"Modello di embedding '{model_id}' non presente in providers.yaml")
        info = models[model_id]
        if info.adapter not in EMBEDDING_ADAPTERS:
            raise ValueError(f"Adapter di embedding '{info.adapter}' non disponibile")
        _embedders[model_id] = EMBEDDING_ADAPTERS[info.adapter](info)
    return _embedders[model_id]


def get_memory_provider() -> ChatProvider:
    """Il modello che estrae i ricordi: quello indicato in VGS_MEMORY_MODEL, altrimenti quello della chat."""
    return get_chat_provider(get_settings().memory_model or None)


@lru_cache
def load_image_models(path: Path | None = None) -> dict[str, ImageInfo]:
    return {m["id"]: ImageInfo(**m) for m in _read(path).get("image_models", [])}


def get_image_provider(model_id: str | None = None) -> ImageProvider:
    model_id = model_id or get_settings().image_model
    models = load_image_models()
    if model_id not in models:
        raise ValueError(f"Modello d'immagine '{model_id}' non presente in providers.yaml")
    info = models[model_id]
    if info.adapter not in IMAGE_ADAPTERS:
        raise ValueError(f"Adapter d'immagine '{info.adapter}' non disponibile")
    return IMAGE_ADAPTERS[info.adapter](info)


@lru_cache
def load_voices(path: Path | None = None) -> dict[str, VoiceInfo]:
    return {m["id"]: VoiceInfo(**m) for m in _read(path).get("voices", [])}


@lru_cache
def load_transcribers(path: Path | None = None) -> dict[str, TranscriberInfo]:
    return {m["id"]: TranscriberInfo(**m) for m in _read(path).get("transcribers", [])}


def get_voice_provider(voice_id: str) -> VoiceProvider:
    voices = load_voices()
    if voice_id not in voices:
        raise ValueError(f"Voce '{voice_id}' non presente in providers.yaml")
    return VOICE_ADAPTERS[voices[voice_id].adapter](voices[voice_id])


def get_transcriber() -> Transcriber:
    model_id = get_settings().transcriber
    models = load_transcribers()
    if model_id not in models:
        raise ValueError(f"Trascrizione '{model_id}' non presente in providers.yaml")
    return TRANSCRIBER_ADAPTERS[models[model_id].adapter](models[model_id])
