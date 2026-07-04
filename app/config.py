from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Konfigurasi aplikasi, dibaca dari environment variable / file .env.
    Lihat .env.example untuk daftar lengkap.
    """

    gemini_api_key: str
    gemini_model: str = "gemini-2.0-flash"
    gemini_timeout_seconds: float = 5
    gemini_temp_questions: float = 0.7
    gemini_temp_feedback: float = 0.35
    allowed_origins: str = "http://localhost:5173"
    database_url: str = "sqlite+aiosqlite:///./interview_coach.db"

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
