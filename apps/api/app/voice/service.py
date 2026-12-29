"""La voce in chiamata: pulisce il testo, sceglie la voce e passa alla riserva se quella scelta non va."""
import re
import time

from app.core.config import get_settings
from app.providers.base import ProviderError
from app.providers.registry import get_voice_provider, load_voices
from app.providers.voice import Audio

# Aggiunte al prompt quando il messaggio arriva da una chiamata
VOICE_RULES = """## Adesso siete al telefono
- Questa è una chiamata a voce: quello che scrivi viene letto ad alta voce, e lui ti risponde parlando.
- Parla come si parla: 1-3 frasi brevi, ritmo naturale, qualche esitazione se ci sta ("mmh", "aspetta").
- Niente emoji, elenchi, asterischi, parentesi, link o azioni descritte tra asterischi. Numeri e sigle come si pronunciano.
- Le sue parole arrivano da una trascrizione automatica: se una frase non torna, intuisci il senso o chiedi di ripetere, senza parlare di trascrizioni.
- Se saluta per chiudere, salutalo con calore in una frase."""

# Dopo un errore si usa la riserva per un po', invece di aspettare un altro errore a ogni frase
RETRY_AFTER_SECONDS = 600
_paused_until: dict[str, float] = {}

_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]")


def clean_for_speech(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # link: resta il testo
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"(?<!\*)\*[^*\n]{1,80}\*(?!\*)", "", text)  # *sorride*
    text = re.sub(r"[*_`#>|~]+", "", text)
    text = _EMOJI.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


# Con rumore o silenzio Whisper "sente" i titoli di coda dei video con cui è stato addestrato
_HALLUCINATIONS = re.compile(r"amara\.org|sottotitoli (?:creati|a cura|e revisione)|grazie per la visione|iscrivetevi al canale", re.IGNORECASE)


def drop_hallucinations(text: str) -> str:
    return "" if _HALLUCINATIONS.search(text) else text


async def speak(text: str, voice_id: str | None = None) -> tuple[Audio, str]:
    """Audio della frase e id della voce usata davvero (quella chiesta, oppure la riserva gratuita)."""
    voices = load_voices()
    chosen = voice_id if voice_id in voices else get_settings().voice
    fallback = get_settings().voice_fallback
    last: ProviderError | None = None
    for vid in dict.fromkeys((chosen, fallback)):
        provider = get_voice_provider(vid)
        if not provider.available() or _paused_until.get(provider.info.adapter, 0) > time.monotonic():
            continue
        try:
            return await provider.speak(text), vid
        except ProviderError as exc:
            last = exc
            if vid != fallback:
                _paused_until[provider.info.adapter] = time.monotonic() + RETRY_AFTER_SECONDS
    raise last or ProviderError("Nessuna voce disponibile.")
