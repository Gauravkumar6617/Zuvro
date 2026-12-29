from pydantic import Base64Bytes, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Zuvro"
    APP_VERSION: int = 1

    DATABASE_URL: PostgresDsn

    # RSA private key (PEM), base64-encoded so it fits on one .env line
    JWT_PRIVATE_KEY: Base64Bytes
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7


# Built at import, so a missing setting stops the service at startup
settings = Settings()
