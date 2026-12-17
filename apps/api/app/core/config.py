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
    login_window_minutes: int = 15

    # Provider AI: file di configurazione e id del modello di chat attivo
    providers_file: Path = Path(__file__).resolve().parents[2] / "providers.yaml"
    chat_model: str = "mock"

    # Quanti messaggi recenti mandare al modello come contesto
    history_messages: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
