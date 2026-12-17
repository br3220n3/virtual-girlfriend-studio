"""Provider finto: risponde senza chiamare nessuna API. Costo zero, utile per sviluppo e test."""
import asyncio
import random
from collections.abc import AsyncIterator

from app.providers.base import ChatMessage, ChatUsage, ModelInfo

_OPENERS = [
    "Mmh, mi piace come la racconti.",
    "Aspetta, fammi capire meglio.",
    "Ok, questa me la segno.",
    "Lo sapevo che prima o poi ne avremmo parlato.",
]


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class MockProvider:
    def __init__(self, info: ModelInfo) -> None:
        self.info = info
        self.delay = float(info.options.get("delay_seconds", 0.03))

    async def stream(self, messages: list[ChatMessage], usage: ChatUsage) -> AsyncIterator[str]:
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        quoted = last_user if len(last_user) <= 80 else last_user[:77] + "..."
        reply = (
            f"{random.choice(_OPENERS)} Mi hai scritto: «{quoted}». "
            "Sono ancora la versione di prova: il modello AI vero arriva nella Fase 4, "
            "ma intanto questo messaggio è salvato e lo ritroverai anche domani."
        )
        usage.input_tokens = sum(_estimate_tokens(m.content) for m in messages)
        usage.output_tokens = _estimate_tokens(reply)
        for word in reply.split(" "):
            await asyncio.sleep(self.delay)
            yield word + " "
