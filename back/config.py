"""Настройки приложения, читаются из файла .env рядом с этим модулем."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Папка back/ — от неё считаем относительные пути из .env.
BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Все переменные окружения LiveBoard в одном месте."""

    secret_key: str = "dev-secret-key-please-change"
    access_token_expire_minutes: int = 720
    database_path: str = "liveboard.db"
    upload_dir: str = "uploads"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def cors_origins_list(self) -> list[str]:
        """Разбирает строку CORS_ORIGINS в список адресов."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def database_file(self) -> Path:
        """Абсолютный путь к файлу SQLite."""
        path = Path(self.database_path)
        return path if path.is_absolute() else BASE_DIR / path

    @property
    def upload_path(self) -> Path:
        """Абсолютный путь к папке с загруженными файлами."""
        path = Path(self.upload_dir)
        return path if path.is_absolute() else BASE_DIR / path


settings = Settings()
