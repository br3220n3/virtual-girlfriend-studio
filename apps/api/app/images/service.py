"""Creazione delle foto di Nora, usata sia dalla Galleria sia dalla chat.

In chat è il modello a decidere: quando gli chiedono una foto chiude la risposta con [FOTO: scena].
Il tag non si mostra mai: PhotoTagFilter lo toglie dallo streaming e ne ricava la scena.
"""
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.character.schema import DEFAULT_SHEET_FILE, CharacterSheet, VisualIdentity, load_sheet_file
from app.core.config import get_settings
from app.providers.base import ProviderError
from app.providers.images import ImageProvider, ImageRequest
from app.providers.registry import get_image_provider

CHARACTERS_DIR = DEFAULT_SHEET_FILE.parent
SIZES = {"portrait": (768, 1024), "square": (1024, 1024), "landscape": (1024, 768)}
MAX_SCENE = 600

# Le scene esplicite non si generano: i provider commerciali non le consentono (content_policy).
_BLOCKED = re.compile(
    r"\b(nud[aoei]|naked|nude|nudity|topless|sex|sesso|porn\w*|erotic\w*|eroti[ck]\w*|nipples?|capezzol\w*|"
    r"genital\w*|lingerie|intimo|seminud\w*|senza vestiti|svestit\w*)\b",
    re.IGNORECASE,
)

_WHO = "the woman in the reference image, same face and same identity"
_PHONE = (
    "Unedited phone snapshot, amateur and spontaneous: slightly tilted imperfect framing, everything in focus, "
    "ordinary available light, slight noise, real skin texture. Not a professional photo, no studio light, "
    "no background blur"
)
# Come è stata scattata la foto: (inizio del prompt, aspetto finale). Il selfie è il predefinito.
SHOTS = {
    "selfie": (
        f"Casual selfie taken by {_WHO}. She is holding the phone herself at arm's length: the camera is the phone, "
        "her extended arm reaches toward the lens at the edge of the frame, her face is close to the camera, "
        "looking into the lens",
        f"{_PHONE}. Front camera wide-angle perspective",
    ),
    "mirror": (
        f"Mirror selfie taken by {_WHO}. She stands in front of a mirror holding a smartphone in one hand, "
        "the phone is visible in the reflection and does not cover her face",
        _PHONE,
    ),
    # Senza volto: niente foto di riferimento, basta il modello leggero
    "outfit": (
        "Mirror photo of an outfit, taken with a phone by {who}, framed strictly from the neck down to the shoes: "
        "the top edge of the picture cuts at her neck, her head and face are completely out of the frame",
        f"{_PHONE}. Headless crop, no face visible anywhere",
    ),
    "friend": (f"Casual phone photo of {_WHO}, taken by a friend standing nearby", _PHONE),
    "pro": (f"Professional portrait photo of {_WHO}", "Professional photography, careful composition and light"),
}
_SHOT_WORDS = [
    ("outfit", re.compile(
        r"\b(outfit (?:photo|selfie)|face not visible|no face|from the neck down|head out of (?:the )?frame|"
        r"senza (?:il )?(?:viso|volto|faccia)|dal collo in gi[uù])(?!\w)", re.IGNORECASE)),
    ("mirror", re.compile(r"\b(mirror|specchio)\b", re.IGNORECASE)),
    ("pro", re.compile(r"\b(professional\w*|photo ?shoot|fotografo|servizio fotografico)\b", re.IGNORECASE)),
    ("friend", re.compile(r"\b(taken by|scattata da|fatta da)\b", re.IGNORECASE)),
]


def detect_shot(scene: str) -> str:
    """Selfie, salvo che la scena dica altro (specchio, scattata da un'amica, foto professionale)."""
    return next((shot for shot, words in _SHOT_WORDS if words.search(scene)), "selfie")


# Scene in cui il viso si vede poco anche se è nell'inquadratura
_FACE_COVERED = re.compile(
    r"\b(sunglasses|occhiali da sole|from behind|back to the camera|di spalle|face (?:hidden|covered))\b", re.IGNORECASE
)
LIGHT_SUFFIX = "-l"


def face_matters(scene: str, shot: str) -> bool:
    return shot != "outfit" and not _FACE_COVERED.search(scene)


PHOTO_RULES = (
    "## Foto\n"
    "Puoi mandare foto tue in questa chat. Quando ti chiedono una foto, un selfie o un'immagine (o di rifarne una), "
    "scrivi una o due frasi e chiudi il messaggio con una riga in questo formato esatto:\n"
    "[FOTO: descrizione in inglese della scena: dove sei, cosa fai, cosa indossi, che luce c'è]\n"
    "Sono selfie che ti scatti tu col telefono, quindi una mano è occupata: descrivi solo cose possibili così. "
    "Se chiede il vestito, il look o il corpo scrivi 'outfit photo, face not visible' e descrivi i vestiti. "
    "Se vuole la figura intera col viso scrivi 'mirror selfie'. All'aperto col sole puoi avere 'sunglasses'. Solo se te lo chiede lui scrivi "
    "'taken by a friend' o 'professional photo'.\n"
    "Gli stili che a lui piacciono di più (scegline uno adatto al momento, variando): selfie allo specchio del bagno "
    "con il telefono in mano e crop top bianco; selfie allo specchio con abito sottoveste in raso; selfie allo specchio "
    "in palestra con top sportivo e shorts; specchio in camera con maglione oversize crema e pantaloni della tuta; "
    "foto rubata per strada con felpa bianca corta, leggings e borsa tote; sera in strada col flash, abito lungo di "
    "pizzo e tacchi, figura intera; selfie dal basso sul divano con t-shirt corta.\n"
    "La foto la allega l'app: non dire mai che non puoi mandarla o che non hai una fotocamera, anche se l'hai detto "
    "prima. Sei sempre vestita e la scena non è mai esplicita. Se non ti chiedono una foto, non usare il formato."
)

# Richiesta inequivocabile: serve quando il modello si dimentica il tag
_REQUEST = re.compile(
    r"^\W*(?:(?:una|un|altra|un'altra|nuova)\s+)*(?:foto|selfie|fotografia)\b(?!\s+(?:è|e'|era|sono|erano)\b)"
    r"|\b(?:manda(?:mi|mela|rmi)?|invia(?:mi|rmi)?|fa(?:mmi|tti|rmi)|mostra(?:mi|rmi)?|scatta(?:mi|ti)?|voglio|vorrei)\s+"
    r"(?:(?:vedere|subito|anche|ancora|ora|adesso|una|un|la|tua|altra|un'altra|nuova|bella)\s+)*"
    r"(?:foto|selfie|fotografia)\b",
    re.IGNORECASE,
)


class ImageError(Exception):
    """Errore già scritto per l'utente, con lo stato HTTP corrispondente."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def build_prompt(identity: VisualIdentity, scene: str, n_refs: int, shot: str = "selfie") -> str:
    opening, look = SHOTS[shot]
    if shot == "outfit":
        # Descrivere il volto lo farebbe comparire: si usa solo la descrizione del corpo
        body = identity.body_prompt or getattr(load_sheet_file().visual_identity, "body_prompt", "")
        opening = opening.format(who=body.strip() or "a woman")
        return ". ".join([opening, f"Scene: {scene.strip()}", f"{look}. Tasteful, non-explicit, fully clothed"])
    if not n_refs:
        opening = opening.replace(_WHO, "a woman")
    elif n_refs > 1:
        opening = opening.replace("reference image,", "reference images,")
    parts = [opening, identity.prompt.strip(), f"Scene: {scene.strip()}"]
    if identity.style:
        parts.append(identity.style.strip())
    # Lo scatto resta per ultimo: pesa più dello stile generico della scheda
    parts.append(f"{look}. Tasteful, fully clothed")
    return ". ".join(parts)


def load_references(identity: VisualIdentity, limit: int) -> list[bytes]:
    refs = []
    for rel in identity.reference_images[:limit]:
        p = (CHARACTERS_DIR / rel).resolve()
        if CHARACTERS_DIR.resolve() in p.parents and p.is_file():
            refs.append(p.read_bytes())
    return refs


def images_dir() -> Path:
    d = get_settings().images_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _main_photos_today() -> int:
    """Foto fatte oggi col modello principale. La quota di Cloudflare riparte a mezzanotte UTC."""
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    return sum(
        1 for p in images_dir().glob("*-*") if not p.stem.endswith(LIGHT_SUFFIX) and p.stat().st_mtime >= midnight
    )


def choose_provider(scene: str, shot: str) -> tuple[ImageProvider, bool]:
    """Il modello fedele quando il viso conta, quello leggero altrimenti o a scorta finita. (provider, è leggero)"""
    main = get_image_provider()
    light_id = main.info.options.get("light_model")
    if not light_id:
        return main, False
    cap = main.info.options.get("max_per_day", 0)
    if face_matters(scene, shot) and not (cap and _main_photos_today() >= cap):
        return main, False
    return get_image_provider(light_id), True


def check_scene(text: str) -> None:
    if _BLOCKED.search(text):
        raise ImageError(422, "Le immagini restano non esplicite: prova con un'altra scena.")


async def generate_image(sheet: CharacterSheet, scene: str, orientation: str = "portrait", shot: str = "auto") -> Path:
    """Genera e salva una foto. Solleva ImageError con un messaggio adatto all'utente."""
    check_scene(scene)
    s = get_settings()
    now = datetime.now(ZoneInfo(s.timezone))
    if s.daily_image_limit and sum(1 for _ in images_dir().glob(f"{now:%Y%m%d}-*")) >= s.daily_image_limit:
        raise ImageError(429, f"Hai raggiunto il limite di {s.daily_image_limit} immagini per oggi.")

    # Le schede salvate prima della Fase 6 non hanno l'identità visiva: si usa quella predefinita
    identity = sheet.visual_identity or load_sheet_file().visual_identity
    if identity is None:
        raise ImageError(409, "La scheda non ha un'identità visiva (visual_identity).")

    if shot == "auto":
        shot = detect_shot(scene)
    provider, light = choose_provider(scene, shot)
    refs = [] if shot == "outfit" else load_references(identity, provider.info.max_references)
    prompt = build_prompt(identity, scene, len(refs), shot)
    w, h = SIZES[orientation]
    try:
        data = await provider.generate(ImageRequest(prompt, w, h, refs))
    except ProviderError as e:
        raise ImageError(502, str(e)) from e

    ext = "png" if data[:4] == b"\x89PNG" else "jpg"
    path = images_dir() / f"{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}{LIGHT_SUFFIX if light else ''}.{ext}"
    path.write_bytes(data)
    return path


def requested_scene(user_text: str) -> str | None:
    """La scena da usare se l'utente ha chiesto chiaramente una foto ma il modello non ha messo il tag."""
    return user_text.strip()[:MAX_SCENE] if _REQUEST.search(user_text) else None


class PhotoTagFilter:
    """Toglie [FOTO: ...] dal testo in streaming, anche quando il tag arriva spezzato in più pezzi."""

    OPEN = "[foto:"

    def __init__(self) -> None:
        self.scene: str | None = None
        self._held = ""

    def feed(self, chunk: str) -> str:
        self._held += chunk
        out = ""
        while self._held:
            start = self._held.find("[")
            if start < 0:
                out, self._held = out + self._held, ""
                break
            out, self._held = out + self._held[:start], self._held[start:]
            head = self._held[: len(self.OPEN)].lower()
            if not self.OPEN.startswith(head):
                out, self._held = out + "[", self._held[1:]
                continue
            end = self._held.find("]")
            if len(head) < len(self.OPEN) or end < 0:
                break  # tag forse incompleto: si aspetta il pezzo successivo
            self._take(self._held[len(self.OPEN) : end])
            self._held = self._held[end + 1 :]
        return out

    def finish(self) -> str:
        """Fine dello streaming: un tag rimasto aperto vale lo stesso, un semplice "[" torna testo."""
        held, self._held = self._held, ""
        if held.lower().startswith(self.OPEN):
            self._take(held[len(self.OPEN) :])
            return ""
        return held

    def _take(self, scene: str) -> None:
        scene = scene.strip()[:MAX_SCENE]
        if self.scene is None and scene:
            self.scene = scene
