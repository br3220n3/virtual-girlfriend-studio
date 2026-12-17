"""Interfacce dei provider AI. Il resto dell'app conosce solo queste, mai un provider specifico."""
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Literal, Protocol


@dataclass
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass
class ModelInfo:
    """Una voce di providers.yaml."""

    id: str
    adapter: str
    model: str
    content_policy: str = "romantic"
    context_window: int = 8000
    price_in_per_mtok: float = 0.0
    price_out_per_mtok: float = 0.0
    options: dict = field(default_factory=dict)


@dataclass
class ChatUsage:
    input_tokens: int = 0
    output_tokens: int = 0


class ChatProvider(Protocol):
    info: ModelInfo

    def stream(self, messages: list[ChatMessage], usage: ChatUsage) -> AsyncIterator[str]:
        """Restituisce la risposta a pezzi. Alla fine `usage` contiene i token consumati."""
        ...


class ProviderError(Exception):
    """Errore del provider con un messaggio mostrabile all'utente."""


async def complete(provider: ChatProvider, messages: list[ChatMessage], usage: ChatUsage) -> str:
    """Risposta intera, senza streaming: serve ai lavori di servizio (es. estrazione dei ricordi)."""
    return "".join([chunk async for chunk in provider.stream(messages, usage)]).strip()


# Marcatore del prompt di estrazione dei ricordi: il provider finto lo riconosce e risponde in JSON.
MEMORY_EXTRACTION_MARKER = "### ESTRAZIONE RICORDI ###"
# Marcatore della richiesta di un messaggio spontaneo (ultimo messaggio del prompt)
SPONTANEOUS_MARKER = "### MESSAGGIO SPONTANEO ###"


@dataclass
class EmbeddingInfo:
    """Una voce embedding_models di providers.yaml."""

    id: str
    adapter: str
    model: str
    dimensions: int
    options: dict = field(default_factory=dict)


class EmbeddingProvider(Protocol):
    """Trasforma testi in vettori per la ricerca semantica dei ricordi."""

    info: EmbeddingInfo

    async def embed(self, texts: list[str]) -> list[list[float]]: ...
