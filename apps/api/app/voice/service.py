"""La voce in chiamata: regole per il prompt e pulizia dei testi."""
import re

# Aggiunte al prompt quando il messaggio arriva da una chiamata
VOICE_RULES = """## Adesso siete al telefono
- Questa è una chiamata a voce: quello che scrivi viene letto ad alta voce, e lui ti risponde parlando.
- Parla come si parla: 1-3 frasi brevi, ritmo naturale, qualche esitazione se ci sta ("mmh", "aspetta").
- Niente emoji, elenchi, asterischi, parentesi, link o azioni descritte tra asterischi. Numeri e sigle come si pronunciano.
- Le sue parole arrivano da una trascrizione automatica: se una frase non torna, intuisci il senso o chiedi di ripetere, senza parlare di trascrizioni.
- Se saluta per chiudere, salutalo con calore in una frase."""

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
