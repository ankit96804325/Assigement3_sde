import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root is two levels up from backend/app/core/config.py
PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _resolve_path(val: str) -> Path:
    p = Path(val)
    if p.is_absolute():
        return p
    return (PROJECT_ROOT / p).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "RoadDocs AI"
    APP_ENV: str = "development"
    DEMO_MODE: bool = True
    SECRET_KEY: str = "dev-secret-key-change-in-production-roaddocs-ai-2026"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000
    FRONTEND_PORT: int = 3000
    NEXT_PUBLIC_API_URL: str = "http://localhost:8000"

    STORAGE_DIR: str = "./storage"
    DATABASE_URL: str = ""
    CHROMA_PERSIST_DIR: str = "./storage/chroma"

    TESSERACT_PATH: str = ""
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    LLM_PROVIDER: str = "openai"  # openai, ollama, mock
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    ASSIGNMENT_VARIANT: str = "A"  # A, B, C, D
    RETRIEVAL_TOP_K: int = 8
    RETRIEVAL_SCORE_THRESHOLD: float = 0.20
    CHUNK_SIZE_CHARS: int = 1200
    CHUNK_OVERLAP_CHARS: int = 200

    WORKER_POLL_INTERVAL_SECONDS: int = 2
    WORKER_MAX_RETRIES: int = 3

    @property
    def storage_path(self) -> Path:
        return _resolve_path(self.STORAGE_DIR)

    @property
    def documents_dir(self) -> Path:
        return self.storage_path / "documents"

    @property
    def extracted_text_dir(self) -> Path:
        return self.storage_path / "extracted_text"

    @property
    def ocr_dir(self) -> Path:
        return self.storage_path / "ocr"

    @property
    def chroma_path(self) -> Path:
        return _resolve_path(self.CHROMA_PERSIST_DIR)

    @property
    def database_dir(self) -> Path:
        return self.storage_path / "database"

    @property
    def temporary_dir(self) -> Path:
        return self.storage_path / "temporary"

    @property
    def logs_dir(self) -> Path:
        return self.storage_path / "logs"

    @property
    def resolved_database_url(self) -> str:
        if self.DATABASE_URL:
            if self.DATABASE_URL.startswith("sqlite:///./"):
                rel = self.DATABASE_URL[len("sqlite:///./"):]
                abs_db = (PROJECT_ROOT / rel).resolve()
                return f"sqlite:///{abs_db.as_posix()}"
            return self.DATABASE_URL
        db_file = self.database_dir / "roaddocs.db"
        return f"sqlite:///{db_file.as_posix()}"

    def ensure_directories(self) -> None:
        for d in [
            self.storage_path,
            self.documents_dir,
            self.extracted_text_dir,
            self.ocr_dir,
            self.chroma_path,
            self.database_dir,
            self.temporary_dir,
            self.logs_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
