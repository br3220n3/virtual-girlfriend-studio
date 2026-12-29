"""Configurazione letta da variabili d'ambiente (file .env in sviluppo)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="VGS_", extra="ignore")

    # postgresql+psycopg://utente:password@host:porta/database
    database_url: str = "postgresql+psycopg://vgs:vgs@localhost:5432/vgs"

    # Sessioni
    session_cookie_name: str = "vgs_session"
    session_ttl_days: int = 30
    # In produzione (HTTPS) deve essere true.
    cookie_secure: bool = False

    # Login: tentativi falliti consentiti per IP nella finestra indicata
    login_max_failures: int = 5
    # ...e in totale, da qualunque IP
    login_max_failures_total: int = 50
    login_window_minutes: int = 15

    # Provider AI: file di configurazione e id del modello di chat attivo
    providers_file: Path = Path(__file__).resolve().parents[2] / "providers.yaml"
    chat_model: str = "mock"

    # Controllo consumi (0 = nessun limite). Il costo è calcolato con i prezzi di providers.yaml.
    daily_message_limit: int = 200
    daily_budget_usd: float = 0.50
    monthly_budget_usd: float = 5.0
    # Fuso orario per "oggi" e "questo mese" nei conteggi
    timezone: str = "Europe/Rome"

    # Quanti messaggi recenti mandare al modello come contesto
    history_messages: int = 20

    # Memoria (Fase 5)
    # Modello che estrae i ricordi dalle conversazioni (vuoto = lo stesso della chat)
    memory_model: str = ""
    # Modello di embedding per la ricerca semantica, uno degli id embedding_models di providers.yaml
    embedding_model: str = "local-multilingual"
    # Dove il modello di embedding locale viene scaricato e tenuto
    models_dir: Path = Path("/models")
    # Ogni quanti messaggi tuoi si aggiornano i ricordi (1 chiamata al modello ogni N messaggi)
    memory_extract_every: int = 6
    # Quanti ricordi pertinenti al messaggio entrano nel prompt, e quanto devono somigliargli (0-1)
    memory_top_k: int = 6
    memory_min_similarity: float = 0.3
    # Ricordi importanti (importanza >= 4) sempre presenti nel prompt, al massimo questi
    memory_core_limit: int = 8

    # Immagini (Fase 6)
    # Modello d'immagine attivo, uno degli id image_models di providers.yaml
    image_model: str = "mock-image"
    # Dove si salvano le immagini generate
    images_dir: Path = Path("/images")
    # Massimo di immagini al giorno (0 = nessun limite): protegge la quota gratuita
    daily_image_limit: int = 20

    # Messaggi spontanei (Fase 8)
    # Ogni quanti secondi lo scheduler controlla se è ora di mandare un messaggio (0 = scheduler spento)
    spontaneous_check_seconds: int = 60
    # Chiavi VAPID per le notifiche: vuote = generate dal server la prima volta e salvate nel database
    vapid_private_key: str = ""
    vapid_public_key: str = ""
    # Contatto richiesto dallo standard VAPID (non viene mostrato a nessuno)
    vapid_subject: str = "mailto:nora@vgs.invalid"

    # Voce (chiamate): id di `voices` e `transcribers` in providers.yaml.
    # Se la voce scelta non ha la chiave o finisce i crediti si passa alla riserva, gratuita e locale.
    voice: str = "aida"
    voice_fallback: str = "calma"
    transcriber: str = "groq-whisper"


@lru_cache
def get_settings() -> Settings:
    return Settings()
