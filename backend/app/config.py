"""Configuração. Toda credencial vem de variável de ambiente; nada fica no código."""
from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    environment: str = "production"  # "development" libera o painel sem senha, só para uso local
    database_url: str = "postgresql+psycopg://viajar:viajar@localhost:5432/viajar"
    redis_url: str = "redis://localhost:6379/0"
    timezone: str = "America/Sao_Paulo"
    public_url: str = "http://localhost:3000"

    app_password: SecretStr | None = None
    session_secret: SecretStr | None = None

    # Travelpayouts / Aviasales Data API (tarifas em cache, grátis)
    travelpayouts_token: SecretStr | None = None
    travelpayouts_base_url: str = "https://api.travelpayouts.com"
    travelpayouts_market: str = "br"
    travelpayouts_daily_limit: int = 5000

    # Duffel (tarifas ao vivo, pago por uso)
    duffel_token: SecretStr | None = None
    duffel_base_url: str = "https://api.duffel.com"
    duffel_daily_limit: int = 60

    # Seats.aero (milhas, assinatura Pro)
    seats_aero_api_key: SecretStr | None = None
    seats_aero_base_url: str = "https://seats.aero/partnerapi"
    seats_aero_daily_limit: int = 900

    # Banco Central - PTAX (aberta, sem chave)
    ptax_base_url: str = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata"

    # Feeds RSS que você autoriza, separados por vírgula
    promo_feed_urls: str = ""

    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    telegram_base_url: str = "https://api.telegram.org"

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    smtp_security: str = "starttls"  # starttls | ssl | none
    alert_email_to: str | None = None

    offer_retention_days: int = 30

    @field_validator("smtp_security")
    @classmethod
    def _security(cls, v: str) -> str:
        if v not in {"starttls", "ssl", "none"}:
            raise ValueError("SMTP_SECURITY deve ser starttls, ssl ou none")
        return v

    @property
    def is_dev(self) -> bool:
        return self.environment == "development"

    @property
    def telegram_ready(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def email_ready(self) -> bool:
        return bool(self.smtp_host and self.smtp_from and self.alert_email_to)


@lru_cache
def get_settings() -> Settings:
    return Settings()
