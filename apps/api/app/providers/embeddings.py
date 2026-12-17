"""Provider di embedding: trasformano un testo in un vettore, per ritrovare i ricordi per significato.

- local: modello open source eseguito nel container con fastembed (ONNX, niente GPU, niente costi).
  Al primo avvio scarica il modello (circa 220 MB) da Hugging Face e lo tiene nel volume `models`.
- hash: vettori calcolati dalle parole, senza modello. Solo per test e prove offline: capisce le
  parole uguali, non i sinonimi.
"""
import asyncio
import hashlib
import math
import re
import threading

from app.core.config import get_settings
from app.providers.base import EmbeddingInfo


class HashEmbeddingProvider:
    def __init__(self, info: EmbeddingInfo) -> None:
        self.info = info

    def _one(self, text: str) -> list[float]:
        vec = [0.0] * self.info.dimensions
        for word in re.findall(r"\w{3,}", text.lower()):
            h = int.from_bytes(hashlib.blake2b(word[:6].encode(), digest_size=8).digest(), "big")
            vec[h % self.info.dimensions] += 1.0 if (h >> 32) & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]


class FastEmbedProvider:
    _lock = threading.Lock()

    def __init__(self, info: EmbeddingInfo) -> None:
        self.info = info
        self._model = None

    def _load(self):
        with self._lock:
            if self._model is None:
                from fastembed import TextEmbedding  # import lento: solo quando serve

                self._model = TextEmbedding(self.info.model, cache_dir=str(get_settings().models_dir))
        return self._model

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._load().embed(texts)]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        # Il calcolo è CPU-bound: fuori dal ciclo asincrono per non bloccare le altre richieste
        return await asyncio.to_thread(self._embed_sync, texts)
