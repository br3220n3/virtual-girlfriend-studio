"""Provider di immagini. Il resto dell'app conosce solo ImageProvider, mai un servizio specifico.

Adapter:
  mock       = immagine finta generata in locale (nessuna chiave, nessun costo): per sviluppo e test
  cloudflare = Cloudflare Workers AI (modelli FLUX.2), con le foto di riferimento del volto
"""
import base64
import json
import logging
import os
import struct
import zlib
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from app.providers.base import ProviderError

log = logging.getLogger(__name__)


@dataclass
class ImageInfo:
    """Una voce image_models di providers.yaml."""

    id: str
    adapter: str
    model: str
    content_policy: str = "suggestive"
    max_references: int = 4
    options: dict = field(default_factory=dict)


@dataclass
class ImageRequest:
    prompt: str
    width: int = 768
    height: int = 1024
    # Foto del volto (bytes JPEG/PNG), da passare al modello come riferimento
    references: list[bytes] = field(default_factory=list)


class ImageProvider(Protocol):
    info: ImageInfo

    async def generate(self, req: ImageRequest) -> bytes:
        """Restituisce l'immagine (PNG o JPEG)."""
        ...


def _png(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    """Un PNG a tinta unita, senza librerie esterne."""
    row = b"\x00" + bytes(rgb) * width
    raw = zlib.compress(row * height)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


class MockImageProvider:
    def __init__(self, info: ImageInfo):
        self.info = info

    async def generate(self, req: ImageRequest) -> bytes:
        # Colore ramato, piccolo: basta a provare il flusso completo
        return _png(max(8, req.width // 16), max(8, req.height // 16), (184, 92, 56))


def _friendly(status: int) -> ProviderError:
    if status in (401, 403):
        return ProviderError("Token Cloudflare non valido o senza il permesso Workers AI. Controlla il file .env.")
    if status == 429:
        return ProviderError("Quota gratuita di Cloudflare per oggi esaurita (o troppe richieste). Riprova domani.")
    if status == 400:
        return ProviderError("Cloudflare ha rifiutato la richiesta: prova a descrivere la scena in un altro modo.")
    return ProviderError(f"Cloudflare non risponde come previsto (errore {status}). Riprova tra poco.")


class CloudflareImageProvider:
    """Workers AI REST: POST /accounts/{id}/ai/run/{modello}, multipart con input_image_0..3."""

    def __init__(self, info: ImageInfo, transport: httpx.AsyncBaseTransport | None = None):
        self.info = info
        self._transport = transport

    def _credentials(self) -> tuple[str, str]:
        o = self.info.options
        account = os.environ.get(o.get("account_id_env", "VGS_CF_ACCOUNT_ID"), "").strip()
        token = os.environ.get(o.get("api_token_env", "VGS_CF_API_TOKEN"), "").strip()
        if not account or not token:
            raise ProviderError("Mancano VGS_CF_ACCOUNT_ID e VGS_CF_API_TOKEN nel file .env.")
        return account, token

    async def generate(self, req: ImageRequest) -> bytes:
        account, token = self._credentials()
        url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{self.info.model}"
        data = {"prompt": req.prompt, "width": str(req.width), "height": str(req.height)}
        if "steps" in self.info.options:
            data["steps"] = str(self.info.options["steps"])
        # Tutto in multipart (campi testo con filename None): è il formato che FLUX.2 si aspetta
        parts = [(k, (None, v)) for k, v in data.items()]
        parts += [
            (f"input_image_{i}", (f"ref{i}.jpg", ref, "image/jpeg"))
            for i, ref in enumerate(req.references[: self.info.max_references])
        ]
        timeout = float(self.info.options.get("timeout_seconds", 120))
        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            r = await client.post(url, headers={"Authorization": f"Bearer {token}"}, files=parts)
        if r.status_code != 200:
            log.warning("Cloudflare immagini %s: %s", r.status_code, r.text[:300])
            raise _friendly(r.status_code)
        if r.headers.get("content-type", "").startswith("image/"):
            return r.content
        try:
            body = r.json()
            return base64.b64decode(body["result"]["image"])
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            raise ProviderError("Risposta di Cloudflare senza immagine.") from e


IMAGE_ADAPTERS = {
    "mock": MockImageProvider,
    "cloudflare": CloudflareImageProvider,
}
