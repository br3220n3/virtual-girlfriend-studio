"""Adapter per le API "compatibili OpenAI" (/chat/completions con streaming SSE).

Lo stesso codice parla con Groq, OpenRouter, Mistral, Google AI Studio, Ollama e LM Studio:
cambia solo la configurazione in providers.yaml (base_url, modello, nome della variabile con la chiave).
"""
import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator

import httpx

from app.providers.base import ChatMessage, ChatUsage, ModelInfo, ProviderError

log = logging.getLogger(__name__)

# Errori temporanei per cui vale la pena riprovare una volta, prima che arrivi il primo pezzo di risposta
_RETRY_STATUS = {500, 502, 503, 504}


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _friendly_error(status: int, provider: str, retry_after: str | None) -> ProviderError:
    if status in (401, 403):
        return ProviderError(f"La chiave API di {provider} non è valida o non ha accesso a questo modello. Controlla il file .env.")
    if status == 402:
        return ProviderError(f"Credito esaurito su {provider}: ricarica o passa a un modello gratuito.")
    if status == 404:
        return ProviderError(f"Il modello configurato non esiste su {provider}. Controlla providers.yaml.")
    if status == 429:
        wait = f" Riprova tra circa {retry_after} secondi." if retry_after and retry_after.isdigit() else " Riprova tra poco."
        return ProviderError(f"Limite di richieste di {provider} raggiunto (piano gratuito).{wait}")
    if status == 400:
        return ProviderError("Il modello ha rifiutato la richiesta. Prova a riformulare il messaggio.")
    return ProviderError(f"{provider} non risponde in questo momento (errore {status}). Riprova tra poco.")


class OpenAICompatProvider:
    def __init__(self, info: ModelInfo, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.info = info
        o = info.options
        if "base_url" not in o:
            raise ValueError(f"Modello '{info.id}': manca options.base_url in providers.yaml")
        self.base_url = str(o["base_url"]).rstrip("/")
        self.provider_name = str(o.get("provider_name", info.id))
        self.api_key_env = o.get("api_key_env")
        self.timeout = float(o.get("timeout_seconds", 60))
        self.max_tokens = int(o.get("max_tokens", 700))
        self.temperature = float(o.get("temperature", 0.8))
        self.extra_body: dict = dict(o.get("extra_body", {}))
        self.extra_headers: dict = dict(o.get("headers", {}))
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key_env:
            key = os.environ.get(self.api_key_env, "").strip()
            if not key:
                raise ProviderError(
                    f"Manca la chiave API: imposta {self.api_key_env} nel file .env e riavvia con docker compose up -d."
                )
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _payload(self, messages: list[ChatMessage]) -> dict:
        return {
            "model": self.info.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "stream_options": {"include_usage": True},
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            **self.extra_body,
        }

    async def stream(self, messages: list[ChatMessage], usage: ChatUsage) -> AsyncIterator[str]:
        headers = self._headers()
        payload = self._payload(messages)
        produced: list[str] = []
        got_usage = False

        async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=10), transport=self._transport) as client:
            for attempt in (1, 2):
                try:
                    async with client.stream("POST", f"{self.base_url}/chat/completions", json=payload, headers=headers) as r:
                        if r.status_code != 200:
                            body = (await r.aread())[:500].decode("utf-8", "replace")
                            log.warning("%s ha risposto %s: %s", self.provider_name, r.status_code, body)
                            if r.status_code in _RETRY_STATUS and attempt == 1:
                                await asyncio.sleep(1.5)
                                continue
                            raise _friendly_error(r.status_code, self.provider_name, r.headers.get("retry-after"))

                        async for line in r.aiter_lines():
                            if not line.startswith("data:"):
                                continue
                            data = line[5:].strip()
                            if data == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data)
                            except json.JSONDecodeError:
                                continue
                            if "error" in chunk:
                                log.warning("%s errore nello stream: %s", self.provider_name, chunk["error"])
                                raise ProviderError("Il modello si è interrotto a metà risposta. Riprova.")
                            if chunk.get("usage"):
                                usage.input_tokens = int(chunk["usage"].get("prompt_tokens") or 0)
                                usage.output_tokens = int(chunk["usage"].get("completion_tokens") or 0)
                                got_usage = True
                            for choice in chunk.get("choices") or []:
                                text = (choice.get("delta") or {}).get("content")
                                if text:
                                    produced.append(text)
                                    yield text
                    break
                except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                    if attempt == 1:
                        await asyncio.sleep(1.5)
                        continue
                    log.warning("%s non raggiungibile: %s", self.provider_name, exc)
                    raise ProviderError(f"Non riesco a raggiungere {self.provider_name}. Controlla la connessione.") from exc
                except httpx.TimeoutException as exc:
                    raise ProviderError(f"{self.provider_name} ci sta mettendo troppo. Riprova tra poco.") from exc

        if not produced:
            raise ProviderError("Il modello ha restituito una risposta vuota. Riprova o riformula.")
        if not got_usage:
            # Alcuni provider non mandano il conteggio: stima prudente, serve solo al controllo consumi
            usage.input_tokens = sum(_estimate_tokens(m.content) for m in messages)
            usage.output_tokens = _estimate_tokens("".join(produced))
