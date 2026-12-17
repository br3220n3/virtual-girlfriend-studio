"""Legge providers.yaml e crea il provider richiesto. Cambiare modello = cambiare configurazione."""
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.providers.base import ChatProvider, ModelInfo
from app.providers.mock import MockProvider
from app.providers.openai_compat import OpenAICompatProvider

ADAPTERS = {
    "mock": MockProvider,
    "openai_compatible": OpenAICompatProvider,
}


@lru_cache
def load_models(path: Path | None = None) -> dict[str, ModelInfo]:
    raw = yaml.safe_load((path or get_settings().providers_file).read_text(encoding="utf-8")) or {}
    return {m["id"]: ModelInfo(**m) for m in raw.get("chat_models", [])}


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
