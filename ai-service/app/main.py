"""
Vellum AI Service - entry point.

Run with: uvicorn app.main:app --reload --port 8500
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.routers import (
    brd, chat, clarify, critic, export, extraction, multimodal, names, pipeline, sessions, validation,
)
from app.utils.logging_config import setup_logging, get_logger

setup_logging()
logger = get_logger(__name__)

for problem in settings.validate():
    logger.error("CONFIG PROBLEM: %s", problem)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
        logger.info("Database tables initialized")
    except Exception as e:
        logger.error("DB init failed: %s", e)
    logger.info(
        "Models | primary=%s | fallback=%s | vision=%s",
        settings.groq_primary_model, settings.groq_fallback_model, settings.groq_vision_model,
    )
    yield


app = FastAPI(title="Vellum AI Service", version="2.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

for module in (pipeline, sessions, export, names, validation, extraction, brd, critic, multimodal, chat, clarify):
    app.include_router(module.router)


@app.get("/health")
def health_check():
    return {"status": "ok", "version": app.version}


@app.get("/")
def root():
    return {"message": "Vellum AI Service is running", "docs": "/docs"}
