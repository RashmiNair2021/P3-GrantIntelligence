"""Central application settings, loaded from environment variables / .env.

Every optional heavy component (Ollama, Faster-Whisper, IndicTrans2,
sentence-transformers, cross-encoder, OCR) is feature-flagged so the app
degrades gracefully on free CPU hosting instead of crashing.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_prefix="P3_", extra="ignore")

    # --- Core ---
    app_name: str = "P3 – AI-Powered Funding Discovery"
    environment: str = "development"  # development | production
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'p3.db'}"
    documents_dir: Path = BASE_DIR / "documents"
    logs_dir: Path = BASE_DIR / "logs"
    timezone: str = "Asia/Kolkata"

    # Demo data is OFF by default. When on, demo records are seeded with
    # is_demo=True and shown with a visible "DEMONSTRATION DATA" banner.
    demo_mode: bool = False

    # --- Security ---
    secret_key: str = "change-me"
    admin_email: str = "admin@example.com"
    admin_password: str = ""  # must be set via env in production
    max_upload_mb: int = 15
    rate_limit_per_minute: int = 30
    retain_audio: bool = False  # recordings are deleted after processing unless user consents

    # --- Scraping ---
    user_agent: str = "P3-GrantIntelligenceBot/1.0 (+https://github.com/; funding-discovery research)"
    request_timeout: int = 25
    request_delay_seconds: float = 2.0
    max_retries: int = 3
    max_pdfs_per_source: int = 25
    use_playwright: bool = False

    # --- AI ---
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    llm_enabled: bool = True
    whisper_model: str = "small"  # tiny | base | small | medium | large-v3
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    embedding_model: str = "BAAI/bge-m3"
    embedding_fallback_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    use_neural_embeddings: bool = False  # TF-IDF fallback when False / unavailable
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    use_reranker: bool = False
    translation_backend: str = "auto"  # auto | indictrans2 | none
    ocr_engine: str = "tesseract"  # tesseract | paddle | none

    # --- API ---
    api_base_url: str = "http://localhost:8000"

    # --- Notifications ---
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "P3 Funding Alerts <no-reply@example.com>"
    telegram_bot_token: str = ""
    whatsapp_api_url: str = ""
    whatsapp_api_token: str = ""

    # --- Scheduler (IST) ---
    scrape_cron_hours: str = "6,18"
    scrape_cron_minute: int = 0

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.documents_dir.mkdir(parents=True, exist_ok=True)
    s.logs_dir.mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
    return s


def load_json_config(name: str) -> dict | list:
    with open(BASE_DIR / "config" / name, encoding="utf-8") as fh:
        return json.load(fh)


def ranking_weights() -> dict[str, float]:
    w = load_json_config("ranking_weights.json")["weights"]
    total = sum(w.values())
    return {k: v / total for k, v in w.items()}
