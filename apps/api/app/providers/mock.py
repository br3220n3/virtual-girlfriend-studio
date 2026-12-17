"""Provider finto: risponde senza chiamare nessuna API. Costo zero, utile per sviluppo e test."""
import asyncio
import json
import random
import re
from collections.abc import AsyncIterator

from app.providers.base import MEMORY_EXTRACTION_MARKER, SPONTANEOUS_MARKER, ChatMessage, ChatUsage, ModelInfo

_OPENERS = [
    "Mmh, mi piace come la racconti.",
    "Aspetta, fammi capire meglio.",
    "Ok, questa me la segno.",
    "Lo sapevo che prima o poi ne avremmo parlato.",
]


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _mock_extraction(messages: list[ChatMessage]) -> str:
    """Estrazione dei ricordi finta: salva le frasi dell'utente che iniziano con "ricorda che"
    e archivia i ricordi esistenti che contengono le parole dopo "dimentica"."""
    text = messages[-1].content
    existing = dict(re.findall(r"^\[(\d+)\] \([^)]*\) (.+)$", text, re.MULTILINE))
    new_part = text.split("NUOVI MESSAGGI:", 1)[-1]
    actions = []
    for line in new_part.splitlines():
        _, _, said = line.partition(": ")
        if m := re.match(r"(?i)\s*ricorda(?:ti)? che (.+)", said):
            actions.append({"op": "add", "category": "fact", "content": m.group(1).strip(), "importance": 4})
        elif m := re.match(r"(?i)\s*dimentica (.+)", said):
            words = m.group(1).lower().split()
            for num, content in existing.items():
                if all(w in content.lower() for w in words):
                    actions.append({"op": "archive", "id": int(num)})
    return json.dumps({"actions": actions}, ensure_ascii=False)


class MockProvider:
    def __init__(self, info: ModelInfo) -> None:
        self.info = info
        self.delay = float(info.options.get("delay_seconds", 0.03))

    async def stream(self, messages: list[ChatMessage], usage: ChatUsage) -> AsyncIterator[str]:
        if messages and MEMORY_EXTRACTION_MARKER in messages[0].content:
            reply = _mock_extraction(messages)
            usage.input_tokens = sum(_estimate_tokens(m.content) for m in messages)
            usage.output_tokens = _estimate_tokens(reply)
            yield reply
            return
        if messages and SPONTANEOUS_MARKER in messages[-1].content:
            kind = re.search(r"Tipo di messaggio: ([^:]+)", messages[-1].content)
            reply = f"Ehi, ti penso. ({kind.group(1).strip() if kind else 'messaggio'} di prova, {random.randint(1, 99999)})"
            usage.input_tokens = sum(_estimate_tokens(m.content) for m in messages)
            usage.output_tokens = _estimate_tokens(reply)
            yield reply
            return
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
