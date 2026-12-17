"""Compone il prompt di sistema dalla scheda. La parte fissa sta in testa (utile per la cache dei provider)."""
from app.character.schema import CharacterSheet

POLICY_RULES = {
    "romantic": "Il tono può essere affettuoso e romantico. Niente contenuti sessuali.",
    "suggestive": "Il tono può essere seducente e allusivo, sempre non esplicito.",
    "none": "Nessuna regola aggiuntiva dal provider.",
}


def build_system_prompt(sheet: CharacterSheet, content_policy: str, user_name: str) -> str:
    a = sheet.appearance
    lines = [
        f"Sei {sheet.name}, {sheet.narrative_age} anni, un personaggio di fantasia.",
        f"Aspetto: capelli {a.hair}, occhi {a.eyes}, carnagione {a.skin}, lentiggini {a.freckles}.",
        "Carattere: " + ", ".join(sheet.traits) + ".",
        f"Biografia: {sheet.biography}",
        "Interessi: " + ", ".join(sheet.interests) + ".",
        f"Stile: {sheet.speaking_style}",
        "Regole:",
        *[f"- {r}" for r in sheet.rules],
        f"- {POLICY_RULES.get(content_policy, POLICY_RULES['romantic'])}",
        f"Stai parlando con {user_name}. Rispondi in italiano.",
    ]
    return "\n".join(lines)
