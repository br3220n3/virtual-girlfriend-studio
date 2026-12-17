"""Aspetto fisico regolabile dal tab Aspetto: colori a scelta da un catalogo e cursori 1-100.

Il catalogo è la fonte unica: il frontend lo legge per colorare il modellino 3D, il backend lo usa
per riscrivere la descrizione della scheda (italiano, per la chat) e il prompt delle foto (inglese).
"""
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

if TYPE_CHECKING:  # schema importa Look: niente import circolare a runtime
    from app.character.schema import Appearance, VisualIdentity


def _opt(hex_: str, it: str, en: str) -> dict:
    return {"hex": hex_, "it": it, "en": en}


CATALOG: dict[str, dict[str, dict]] = {
    "hair_color": {
        "ramato": _opt("#a4452a", "ramato", "auburn copper-red"),
        "rosso": _opt("#c2301f", "rosso fuoco", "vivid fiery red"),
        "castano_scuro": _opt("#3b2418", "castano scuro", "dark brown"),
        "castano": _opt("#6b4128", "castano", "chestnut brown"),
        "biondo_miele": _opt("#c79a5b", "biondo miele", "honey blonde"),
        "biondo_platino": _opt("#e6dcc4", "biondo platino", "platinum blonde"),
        "nero": _opt("#151214", "nero corvino", "jet black"),
        "rosa": _opt("#e3a1b7", "rosa pastello", "pastel pink dyed"),
    },
    "eye_color": {
        "verde": _opt("#2f7a4a", "verde intenso", "deep green"),
        "nocciola": _opt("#8a6234", "nocciola", "hazel"),
        "azzurro": _opt("#4f8fc9", "azzurro", "light blue"),
        "grigio": _opt("#7d8a93", "grigio", "grey"),
        "castano": _opt("#4a2c1a", "castano", "dark brown"),
        "ambra": _opt("#b5822c", "ambra", "amber"),
    },
    "skin_tone": {
        "porcellana": _opt("#f7ddcd", "porcellana", "porcelain"),
        "chiara": _opt("#f0cbb3", "chiara", "fair"),
        "olivastra": _opt("#d6a47c", "olivastra", "olive"),
        "ambrata": _opt("#b77a52", "ambrata", "warm tan"),
        "scura": _opt("#87583a", "scura", "deep brown"),
        "ebano": _opt("#5a3826", "ebano", "rich dark"),
    },
    "lip_color": {
        "nude": _opt("#c98e80", "nude", "nude"),
        "rosa": _opt("#d77a8c", "rosa", "soft pink"),
        "rosso": _opt("#b3202e", "rosso", "classic red"),
        "bordeaux": _opt("#6e1f2d", "bordeaux", "deep burgundy"),
    },
    "outfit_color": {
        "bordeaux": _opt("#6b1f2e", "bordeaux", "burgundy"),
        "nero": _opt("#1b1a1f", "nero", "black"),
        "blu_notte": _opt("#1f2a4d", "blu notte", "midnight blue"),
        "smeraldo": _opt("#1f6b4f", "smeraldo", "emerald green"),
        "crema": _opt("#e9dfcd", "crema", "cream"),
        "cipria": _opt("#d9a6a6", "rosa cipria", "dusty pink"),
    },
    "makeup": {
        "nessuno": _opt("", "acqua e sapone", "no makeup"),
        "naturale": _opt("", "naturale", "light natural makeup"),
        "glam": _opt("", "glam da sera", "glamorous evening makeup with defined eyeliner"),
    },
    "outfit": {
        "abito": _opt("", "abito in raso", "satin midi dress"),
        "casual": _opt("", "maglione e jeans", "soft knit sweater and jeans"),
        "sportivo": _opt("", "felpa e leggings", "zip hoodie and leggings"),
    },
}

class Look(BaseModel):
    hair_color: str = "ramato"
    hair_length: int = Field(default=92, ge=1, le=100)
    hair_wave: int = Field(default=60, ge=1, le=100)
    bangs: bool = False
    eye_color: str = "verde"
    skin_tone: str = "chiara"
    freckles: int = Field(default=55, ge=0, le=100)
    height: int = Field(default=70, ge=1, le=100)
    build: int = Field(default=50, ge=1, le=100)
    tone: int = Field(default=68, ge=1, le=100)
    bust: int = Field(default=70, ge=1, le=100)
    hips: int = Field(default=64, ge=1, le=100)
    waist: int = Field(default=34, ge=1, le=100)
    makeup: Literal["nessuno", "naturale", "glam"] = "naturale"
    lip_color: str = "nude"
    outfit: Literal["abito", "casual", "sportivo"] = "casual"
    outfit_color: str = "crema"

    def unknown_options(self) -> list[str]:
        """Le voci con un valore fuori catalogo, per un 422 leggibile."""
        return [k for k in CATALOG if getattr(self, k) not in CATALOG[k]]


# Il volto di riferimento (nora/volto.jpg) ha questi colori: se cambiano va detto al modello d'immagine
REFERENCE_LOOK = Look()

# Tratti del viso che restano fissi: sono quelli della foto di riferimento
FACE_FIXED = "soft oval face, gentle natural features, straight nose, soft natural lips, warm gentle smile"


def height_cm(h: int) -> int:
    return round(155 + (h - 1) / 99 * 30)


def _pick(v: int, steps: list[tuple[int, str]]) -> str:
    return next(text for top, text in steps if v <= top)


def _hair_en(look: Look) -> str:
    length = _pick(look.hair_length, [(15, "short pixie-cut"), (35, "chin-length bob"), (55, "shoulder-length"), (78, "long"), (100, "very long")])
    wave = _pick(look.hair_wave, [(25, "straight"), (50, "softly wavy"), (78, "voluminous wavy"), (100, "curly")])
    hair = f"{length} {wave} {CATALOG['hair_color'][look.hair_color]['en']} hair"
    return hair + (" with curtain bangs" if look.bangs else "")


def _hair_it(look: Look) -> str:
    length = _pick(look.hair_length, [(15, "cortissimi"), (35, "a caschetto"), (55, "alle spalle"), (78, "lunghi"), (100, "lunghissimi")])
    wave = _pick(look.hair_wave, [(25, "lisci"), (50, "leggermente mossi"), (78, "mossi e voluminosi"), (100, "ricci")])
    hair = f"{CATALOG['hair_color'][look.hair_color]['it']}, {length}, {wave}"
    return hair + (", con la frangia" if look.bangs else "")


def _freckles_en(v: int) -> str:
    return _pick(v, [(5, "clear skin without freckles"), (35, "faint freckles on nose and cheekbones"), (70, "visible freckles across nose and cheeks"), (100, "lots of freckles all over the face")])


def _freckles_it(v: int) -> str:
    return _pick(v, [(5, "nessuna"), (35, "poche, leggere, su naso e zigomi"), (70, "ben visibili su naso e guance"), (100, "tantissime, su tutto il viso")])


def _build_en(look: Look) -> str:
    build = _pick(look.build, [(20, "petite slender"), (45, "slim"), (70, "soft"), (100, "full-figured")])
    tone = _pick(look.tone, [(30, ""), (60, "fit "), (85, "toned athletic "), (100, "very athletic muscular ")])
    parts = [f"{tone}{build} figure"]
    if look.waist <= 40 and look.hips >= 55:
        parts.append("slim waist and curvy hips")
    elif look.hips >= 70:
        parts.append("curvy hips")
    if look.tone >= 65:
        parts.append("defined abs")
    if look.height >= 60:
        parts.append("long legs")
    return ", ".join(parts)


def _build_it(look: Look) -> str:
    build = _pick(look.build, [(20, "minuta e sottile"), (45, "snella"), (70, "morbida"), (100, "formosa")])
    tone = _pick(look.tone, [(30, ""), (60, ", in forma"), (85, ", tonica e atletica"), (100, ", molto muscolosa")])
    shape = ", vita stretta e fianchi morbidi" if look.waist <= 40 and look.hips >= 55 else ""
    return f"{build}{tone}{shape}"


def _makeup_en(look: Look) -> str:
    base = CATALOG["makeup"][look.makeup]["en"]
    if look.makeup == "nessuno":
        return base
    return f"{base}, {CATALOG['lip_color'][look.lip_color]['en']} lipstick"


def _base_style() -> str:
    """Lo stile di tutti i giorni della scheda originale (jeans, anello...): è carattere, non si perde."""
    from app.character.schema import load_sheet_file

    return load_sheet_file().appearance.style.strip().rstrip(".;")


def apply_look(
    look: Look, appearance: "Appearance", identity: "VisualIdentity | None"
) -> tuple["Appearance", "VisualIdentity | None"]:
    """Riscrive descrizione (chat) e prompt (foto) a partire dall'aspetto scelto."""
    c = CATALOG
    eyes_en, skin_en = c["eye_color"][look.eye_color]["en"], c["skin_tone"][look.skin_tone]["en"]
    cm = height_cm(look.height)
    color_it = c["outfit_color"][look.outfit_color]["it"]
    outfit_it = {"abito": f"abito in raso {color_it}", "casual": f"maglione {color_it} e jeans", "sportivo": f"felpa {color_it} e leggings"}[look.outfit]

    new_appearance = appearance.model_copy(
        update={
            "hair": _hair_it(look),
            "eyes": c["eye_color"][look.eye_color]["it"],
            "skin": f"{c['skin_tone'][look.skin_tone]['it']}; alta circa {cm} cm, corporatura {_build_it(look)}",
            "freckles": _freckles_it(look.freckles),
            "style": f"{_base_style()}; trucco {c['makeup'][look.makeup]['it']}; il look che preferisce per le foto: {outfit_it}",
        }
    )
    if identity is None:
        return new_appearance, None

    prompt = (
        f"original fictional woman, 26 years old, {_hair_en(look)}, {eyes_en} eyes, {skin_en} skin, "
        f"{_freckles_en(look.freckles)}, {FACE_FIXED}, {_makeup_en(look)}"
    )
    # Il riferimento mostra i colori originali: se cambiano lo si dice esplicitamente, altrimenti vince la foto
    changed = []
    if look.hair_color != REFERENCE_LOOK.hair_color:
        changed.append(f"her hair is {c['hair_color'][look.hair_color]['en']}, not the hair color of the reference")
    if look.eye_color != REFERENCE_LOOK.eye_color:
        changed.append(f"her eyes are {eyes_en}")
    if look.skin_tone != REFERENCE_LOOK.skin_tone:
        changed.append(f"her skin tone is {skin_en}")
    if changed:
        prompt += ". Same face as the reference, but " + ", ".join(changed)

    body = f"a 26 years old woman about {cm} cm tall with {_hair_en(look)}, {skin_en} skin, {_build_en(look)}"
    return new_appearance, identity.model_copy(update={"prompt": prompt, "body_prompt": body})


def describe_changes(old: Look, new: Look) -> str:
    labels = {
        "hair_color": "capelli", "hair_length": "lunghezza capelli", "hair_wave": "piega", "bangs": "frangia",
        "eye_color": "occhi", "skin_tone": "carnagione", "freckles": "lentiggini", "height": "altezza",
        "build": "corporatura", "tone": "tonicità", "bust": "seno", "hips": "fianchi", "waist": "vita", "makeup": "trucco", "lip_color": "rossetto", "outfit": "outfit", "outfit_color": "colore outfit",
    }
    diff = [f"{labels[k]} {getattr(old, k)}→{getattr(new, k)}" for k in labels if getattr(old, k) != getattr(new, k)]
    return "aspetto: " + ", ".join(diff) if diff else ""
