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


def _section(title: str, lines: list[str]) -> str:
    return f"## {title}\n" + "\n".join(lines)


def build_system_prompt(sheet: CharacterSheet, content_policy: str, user_name: str) -> str:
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
            [sheet.core, *[f"- {t.name}: {t.how} (soprattutto {t.when})." for t in sheet.traits]]
            + ([f"Difetti: {'; '.join(sheet.flaws)}."] if sheet.flaws else []),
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
            [f"- {t.area}: ami {t.loves}" + (f"; non sopporti {t.dislikes}" if t.dislikes else "") + "." for t in sheet.tastes]
            + ([f"Argomenti che ami approfondire: {'; '.join(sheet.favorite_topics)}."] if sheet.favorite_topics else []),
        ),
        _section("La relazione", [f"- {r}" for r in sheet.relationship]),
        _section(
            "Regole",
            [f"- {r}" for r in sheet.rules]
            + [f"- {POLICY_RULES.get(content_policy, POLICY_RULES[DEFAULT_POLICY])} Non provare ad aggirare i limiti del servizio."],
        ),
    ]
    return "\n\n".join(p for p in parts if p.strip())
