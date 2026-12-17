"""Quando mandare il prossimo messaggio spontaneo. Solo calcoli, niente database: facile da testare.

Regole:
- i minuti consentiti di un giorno sono quelli dentro la fascia oraria e fuori dalla pausa;
- vengono divisi in `per_day` blocchi uguali, e in ogni blocco c'è al massimo un messaggio,
  a un minuto scelto a caso (così l'orario non è sempre lo stesso);
- tra due messaggi passano almeno MIN_GAP;
- solo nei giorni scelti.
"""
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

MIN_GAP = timedelta(hours=2)
DAY = 24 * 60


@dataclass
class Rules:
    per_day: int
    days: str  # "0123456", 0 = lunedì
    window_start: int
    window_end: int
    quiet_start: int | None = None
    quiet_end: int | None = None


def _in_range(minute: int, start: int, end: int) -> bool:
    """Intervallo [start, end) che può scavalcare la mezzanotte (es. 22:00-07:00)."""
    if start == end:
        return False
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end


def allowed_minutes(r: Rules) -> list[int]:
    out = []
    for m in range(DAY):
        if not _in_range(m, r.window_start, r.window_end):
            continue
        if r.quiet_start is not None and r.quiet_end is not None and _in_range(m, r.quiet_start, r.quiet_end):
            continue
        out.append(m)
    # Una fascia che scavalca la mezzanotte (es. 20:00-01:00) conta in ordine dalla sua apertura
    out.sort(key=lambda m: (m - r.window_start) % DAY)
    return out


def blocks(r: Rules) -> list[list[int]]:
    minutes = allowed_minutes(r)
    n = max(1, min(r.per_day, len(minutes)))
    if not minutes:
        return []
    size = len(minutes) / n
    return [minutes[round(i * size) : round((i + 1) * size)] for i in range(n)]


def _at(day: date, minute: int, tz: ZoneInfo, window_start: int) -> datetime:
    # I minuti dopo la mezzanotte di una fascia che la scavalca appartengono al giorno dopo
    extra = 1 if minute < window_start else 0
    return datetime.combine(day + timedelta(days=extra), time(minute // 60, minute % 60), tzinfo=tz)


def next_time(
    r: Rules, now: datetime, tz: ZoneInfo, last_sent: datetime | None = None, rng: random.Random | None = None
) -> datetime | None:
    """Il prossimo istante utile (con fuso), o None se le regole non lasciano spazio a nessun messaggio."""
    rng = rng or random
    if r.per_day < 1 or not r.days:
        return None
    parts = blocks(r)
    if not parts:
        return None
    earliest = now + timedelta(minutes=1)
    if last_sent is not None:
        earliest = max(earliest, last_sent + MIN_GAP)
    local_now = now.astimezone(tz)
    for offset in range(-1, 9):
        day = local_now.date() + timedelta(days=offset)
        if str(day.weekday()) not in r.days:
            continue
        for part in parts:
            # Un messaggio per blocco: se l'ultimo è caduto in questo blocco, il blocco è già usato
            start, end = _at(day, part[0], tz, r.window_start), _at(day, part[-1], tz, r.window_start)
            if last_sent is not None and start <= last_sent <= end + timedelta(minutes=1):
                continue
            usable = [m for m in part if _at(day, m, tz, r.window_start) >= earliest]
            if usable:
                return _at(day, rng.choice(usable), tz, r.window_start)
    return None


def kind_for(local_minute: int, enabled: list[str], has_memories: bool, rng: random.Random | None = None) -> str | None:
    """Che tipo di messaggio mandare a quell'ora, tra quelli attivati."""
    rng = rng or random
    if local_minute < 11 * 60 and local_minute >= 4 * 60:
        natural = "buongiorno"
    elif local_minute >= 19 * 60 or local_minute < 4 * 60:
        natural = "sera"
    else:
        natural = "giorno"
    options = [natural] if natural in enabled else []
    if "ricordo" in enabled and has_memories:
        options.append("ricordo")
    if not options and natural == "giorno" and "ricordo" in enabled:
        options = ["ricordo"]
    return rng.choice(options) if options else None
