"""
Central configuration for the Vellum AI Service.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load ai-service/.env for local runs. Real environment variables take priority.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


@dataclass(frozen=True)
class Settings:
    """Immutable settings loaded once at startup."""

    # ── Groq LLM ──────────────────────────────────────────────────
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_primary_model: str = os.getenv("GROQ_PRIMARY_MODEL", "openai/gpt-oss-20b")
    groq_fallback_model: str = os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-120b")
    groq_vision_model: str = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")

    # ── Service ───────────────────────────────────────────────────
    service_port: int = int(os.getenv("SERVICE_PORT", "8500"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    cors_origins: str = os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,https://vellum11.netlify.app"
    )
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "10"))

    # ── Retry ─────────────────────────────────────────────────────
    llm_max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "2"))
    llm_retry_base_delay: float = float(os.getenv("LLM_RETRY_BASE_DELAY", "1.0"))

    # ── Uploads ───────────────────────────────────────────────────
    max_file_size_bytes: int = int(os.getenv("MAX_FILE_SIZE_BYTES", str(5 * 1024 * 1024)))

    # ── Database (Supabase PostgreSQL) ────────────────────────────
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///vellum.db")

    # ── Auth (Supabase JWT) ───────────────────────────────────────
    # SUPABASE_URL is used to fetch the public signing keys (current Supabase projects).
    # SUPABASE_JWT_SECRET is only needed for projects still on the legacy HS256 secret.
    supabase_url: str = os.getenv("SUPABASE_URL", "").rstrip("/")
    supabase_jwt_secret: str = os.getenv("SUPABASE_JWT_SECRET", "")

    def validate(self) -> list[str]:
        problems = []
        if not self.groq_api_key:
            problems.append("GROQ_API_KEY is not set - LLM calls will fail")
        if not self.supabase_url and not self.supabase_jwt_secret:
            problems.append("SUPABASE_URL is not set - every authenticated request will be rejected")
        return problems


# Singleton instance - import this everywhere
settings = Settings()
