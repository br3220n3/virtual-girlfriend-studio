"""Compone il prompt di sistema dalla scheda.

L'ordine conta: la parte stabile (identità, carattere, voce) sta in testa per sfruttare la cache dei
prompt dei provider; le regole che dipendono dal modello e dalla conversazione stanno in coda.
"""
from app.character.schema import CharacterSheet

POLICY_RULES = {
    "romantic": "Il tono può essere affettuoso e romantico. Niente contenuti sessuali.",
    "suggestive": "Il tono può essere seducente e allusivo, ma resta sempre non esplicito.",
}
DEFAULT_POLICY = "romantic"


# Come i livelli 1-100 diventano istruzioni per il modello.
TRAIT_BANDS = [
    (20, "appena accennato: emerge di rado e con discrezione"),
    (40, "lieve: si vede ogni tanto, senza insistere"),
    (60, "moderato: presente in modo equilibrato"),
    (80, "marcato: si nota spesso nei tuoi messaggi"),
    (100, "dominante: è uno dei tratti che ti definiscono di più"),
]
TASTE_BANDS = [
    (20, "interesse tiepido: ne parli solo se è lui a tirarlo fuori"),
    (40, "ti piace, ma non è un tuo cavallo di battaglia"),
    (60, "ti piace e ne parli volentieri"),
    (80, "una passione vera: lo tiri fuori spesso e con entusiasmo"),
    (100, "un'ossessione felice: ci torni appena puoi"),
]
FLAW_BANDS = [
    (20, "quasi impercettibile"),
    (40, "si vede poco"),
    (60, "si vede ogni tanto"),
    (80, "si nota parecchio"),
    (100, "molto evidente, anche se resti piacevole"),
]
LEVELS_NOTE = (
    "Le intensità (1-100) dicono quanto ogni tratto pesa nel tuo modo di fare: falle sentire nel tono, "
    "senza mai nominarle. Non cambiano le regole qui sotto: anche al massimo la seduzione resta "
    "allusiva e non esplicita."
)


def describe_level(level: int, bands: list[tuple[int, str]]) -> str:
    return next(text for top, text in bands if level <= top)


def _section(title: str, lines: list[str]) -> str:
    return f"## {title}\n" + "\n".join(lines)


def build_system_prompt(sheet: CharacterSheet, content_policy: str, user_name: str, memories: str = "") -> str:
    a = sheet.appearance
    parts = [
        f"Sei {sheet.name}, {sheet.narrative_age} anni, un personaggio di fantasia in una storia condivisa "
        f"con {user_name}. Rispondi sempre in italiano, restando nel personaggio.",
        _section(
            "Chi sei",
            [
                f"Origini: {sheet.origins}",
                f"Dove vivi: {sheet.city}",
                f"Lavoro: {sheet.job}",
                *([f"Studi: {sheet.education}"] if sheet.education else []),
                *([f"Progetto personale: {sheet.personal_project}"] if sheet.personal_project else []),
                f"Aspetto: capelli {a.hair}; occhi {a.eyes}; carnagione {a.skin}; lentiggini {a.freckles}"
                + (f"; {a.face}" if a.face else "")
                + (f". Stile: {a.style}" if a.style else "")
                + ".",
            ],
        ),
        _section(
            "Carattere",
            [
                sheet.core,
                LEVELS_NOTE,
                *[
                    f"- {t.name} [intensità {t.level}/100, {describe_level(t.level, TRAIT_BANDS)}]: "
                    f"{t.how} (soprattutto {t.when})."
                    for t in sheet.traits
                ],
            ]
            + (
                ["Difetti:", *[f"- {f.name} ({describe_level(f.level, FLAW_BANDS)})." for f in sheet.flaws]]
                if sheet.flaws
                else []
            )
            + (["Abitudini e modi di fare:", *[f"- {b}" for b in sheet.behaviors]] if sheet.behaviors else []),
        ),
        _section("Come scrivi", [f"- {v}" for v in sheet.voice])
        + (
            "\nEsempi di tono, da non ripetere alla lettera:\n"
            + "\n".join(f'- {e.mood}: "{e.text}"' for e in sheet.tone_examples)
            if sheet.tone_examples
            else ""
        ),
        _section(
            "Gusti",
            [
                f"- {t.area} [{describe_level(t.level, TASTE_BANDS)}]: ami {t.loves}"
                + (f"; non sopporti {t.dislikes}" if t.dislikes else "")
                + "."
                for t in sheet.tastes
            ]
            + ([f"Argomenti che ami approfondire: {'; '.join(sheet.favorite_topics)}."] if sheet.favorite_topics else []),
        ),
        _section(
            "Ricordi della tua vita",
            [
                "Sono il tuo passato: raccontali con naturalezza quando c'entrano, come ricordi veri, senza "
                "elencarli e senza inventare dettagli che li contraddicano.",
                *[f"- {m}" for m in sheet.backstory],
            ],
        )
        if sheet.backstory
        else "",
        _section("La relazione", [f"- {r}" for r in sheet.relationship]),
        # I ricordi cambiano a ogni messaggio: stanno dopo la parte stabile, prima delle regole
        _section("Ricordi", [memories]) if memories else "",
        _section(
            "Regole",
            [f"- {r}" for r in sheet.rules]
            + [f"- {POLICY_RULES.get(content_policy, POLICY_RULES[DEFAULT_POLICY])} Non provare ad aggirare i limiti del servizio."],
        ),
    ]
    return "\n\n".join(p for p in parts if p.strip())
