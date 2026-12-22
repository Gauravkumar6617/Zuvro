import os 
from pydantic_settings import SettingsConfigDict,BaseSettings
from pydantic import PostgresDsn ,RedisDsn
class Settings(BaseSettings):
    model_config=SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Zurvo"
    APP_VERSION: int = 1

    DATABASE_URL:PostgresDsn

    REDIS_URL:RedisDsn
    JWT_SECRET_KEY: str 
    JWT_ALGORITHM:str
    ACCESS_TOKEN_EXPIRE_MINUTES:int




    
