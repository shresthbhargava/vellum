"""
Central configuration for the Vellum AI Service.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# For local runs. Priority: real environment variables, then ai-service/.env,
# then the .env.local that `neon deploy` writes in the repository root.
_SERVICE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_SERVICE_DIR / ".env")
load_dotenv(_SERVICE_DIR.parent / ".env.local")


@dataclass(frozen=True)
class Settings:
    """Immutable settings loaded once at startup."""

    # ── Groq LLM ──────────────────────────────────────────────────
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_primary_model: str = os.getenv("GROQ_PRIMARY_MODEL", "openai/gpt-oss-20b")
    groq_fallback_model: str = os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-120b")
    groq_vision_model: str = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")

    # ── Web search (optional; competitor research cites sources when set) ──
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "")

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

    # ── Database (Neon Postgres, pooled connection string) ────────────────────────────
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///vellum.db")

    # ── Auth (Neon Auth) ──────────────────────────────────────────
    neon_auth_base_url: str = os.getenv("NEON_AUTH_BASE_URL", "").rstrip("/")

    def validate(self) -> list[str]:
        problems = []
        if not self.groq_api_key:
            problems.append("GROQ_API_KEY is not set - LLM calls will fail")
        if not self.neon_auth_base_url:
            problems.append("NEON_AUTH_BASE_URL is not set - every authenticated request will be rejected")
        return problems


# Singleton instance - import this everywhere
settings = Settings()
