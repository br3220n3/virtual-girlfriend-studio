"""Adapter compatibile OpenAI, provato con un server finto (nessuna chiamata a internet)."""
import json

import httpx
import pytest

from app.providers.base import ChatMessage, ChatUsage, ModelInfo, ProviderError
from app.providers.openai_compat import OpenAICompatProvider

MSGS = [ChatMessage("system", "Sei Nora."), ChatMessage("user", "Ciao!")]


def _info(**options) -> ModelInfo:
    return ModelInfo(
        id="test", adapter="openai_compatible", model="modello-x",
        options={"base_url": "https://esempio.test/v1", "api_key_env": "VGS_TEST_KEY", "provider_name": "Prova", **options},
    )


def _sse(*chunks: dict) -> bytes:
    return ("".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n").encode()


async def _collect(provider, usage=None):
    usage = usage or ChatUsage()
    return "".join([t async for t in provider.stream(MSGS, usage)]), usage


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("VGS_TEST_KEY", "chiave-segreta")


async def test_streams_text_and_usage():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        body = _sse(
            {"choices": [{"delta": {"role": "assistant"}}]},
            {"choices": [{"delta": {"content": "Ciao "}}]},
            {"choices": [{"delta": {"reasoning": "pensiero nascosto"}}]},
            {"choices": [{"delta": {"content": "a te."}}]},
            {"choices": [], "usage": {"prompt_tokens": 42, "completion_tokens": 7}},
        )
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    p = OpenAICompatProvider(_info(extra_body={"reasoning_effort": "low"}), transport=httpx.MockTransport(handler))
    text, usage = await _collect(p)
    assert text == "Ciao a te."
    assert (usage.input_tokens, usage.output_tokens) == (42, 7)
    assert seen["auth"] == "Bearer chiave-segreta"
    assert seen["body"]["model"] == "modello-x"
    assert seen["body"]["stream"] is True
    assert seen["body"]["reasoning_effort"] == "low"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "Sei Nora."}


async def test_estimates_usage_when_missing():
    body = _sse({"choices": [{"delta": {"content": "Risposta senza conteggio dei token"}}]})
    p = OpenAICompatProvider(_info(), transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body)))
    _, usage = await _collect(p)
    assert usage.input_tokens > 0 and usage.output_tokens > 0


async def test_missing_key(monkeypatch):
    monkeypatch.delenv("VGS_TEST_KEY")
    p = OpenAICompatProvider(_info(), transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    with pytest.raises(ProviderError, match="VGS_TEST_KEY"):
        await _collect(p)


@pytest.mark.parametrize(
    "status,words",
    [(401, "chiave API"), (402, "Credito esaurito"), (404, "non esiste"), (429, "Limite di richieste"), (418, "errore 418")],
)
async def test_http_errors_are_friendly(status, words):
    transport = httpx.MockTransport(lambda r: httpx.Response(status, json={"error": "x"}, headers={"retry-after": "20"}))
    with pytest.raises(ProviderError, match=words):
        await _collect(OpenAICompatProvider(_info(), transport=transport))


async def test_retries_once_on_server_error(monkeypatch):
    monkeypatch.setattr("app.providers.openai_compat.asyncio.sleep", _no_sleep)
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, content=_sse({"choices": [{"delta": {"content": "Eccomi"}}]}))

    text, _ = await _collect(OpenAICompatProvider(_info(), transport=httpx.MockTransport(handler)))
    assert text == "Eccomi" and len(calls) == 2


async def test_connection_error(monkeypatch):
    monkeypatch.setattr("app.providers.openai_compat.asyncio.sleep", _no_sleep)

    def handler(request):
        raise httpx.ConnectError("rete giù")

    with pytest.raises(ProviderError, match="raggiungere Prova"):
        await _collect(OpenAICompatProvider(_info(), transport=httpx.MockTransport(handler)))


async def test_empty_reply_is_an_error():
    p = OpenAICompatProvider(_info(), transport=httpx.MockTransport(lambda r: httpx.Response(200, content=_sse())))
    with pytest.raises(ProviderError, match="vuota"):
        await _collect(p)


async def _no_sleep(_seconds):
    return None


def test_all_configured_models_load():
    from app.providers.registry import ADAPTERS, load_models

    models = load_models()
    assert "groq-gpt-oss" in models and "mock" in models
    for m in models.values():
        assert m.adapter in ADAPTERS
        assert m.content_policy in ("romantic", "suggestive")
