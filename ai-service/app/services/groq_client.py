import time
from contextvars import ContextVar
from typing import Any

import groq
from groq import GroqError

from app.config import settings
from app.utils.logging_config import get_logger
from app.utils.prompting import SYSTEM_RULES

logger = get_logger(__name__)

_client: groq.Groq | None = None

# When set, every successful call is appended to it. asyncio.to_thread copies the
# context into its worker thread, so each pipeline step can meter its own calls.
usage_log: ContextVar[list | None] = ContextVar("usage_log", default=None)


def get_client() -> groq.Groq:
    global _client
    if _client is None:
        if not settings.groq_api_key:
            raise RuntimeError(
                "GROQ_API_KEY is not set. Create a .env file with "
                "GROQ_API_KEY=gsk_your_key_here"
            )
        _client = groq.Groq(api_key=settings.groq_api_key)
        logger.info("Groq client initialized")
    return _client


def get_model_name(use_primary: bool = True, use_vision: bool = False) -> str:
    if use_vision:
        return settings.groq_vision_model
    return settings.groq_primary_model if use_primary else settings.groq_fallback_model


def call_llm(
    messages: list[dict[str, Any]],
    *,
    use_primary: bool = True,
    use_vision: bool = False,
    temperature: float = 0.2,
    response_format: dict | None = None,
) -> str:
    client = get_client()
    if not use_vision:
        messages = [{"role": "system", "content": SYSTEM_RULES}, *messages]

    # Every text call falls back to the other model, so one retired or
    # rate-limited model does not take the whole pipeline down.
    if use_vision:
        models_to_try = [get_model_name(use_vision=True)]
    else:
        first = get_model_name(use_primary=use_primary)
        second = get_model_name(use_primary=not use_primary)
        models_to_try = list(dict.fromkeys([first, second]))

    last_error: Exception | None = None

    for model_name in models_to_try:
        for attempt in range(settings.llm_max_retries + 1):
            try:
                start = time.time()

                kwargs: dict[str, Any] = {
                    "model": model_name,
                    "messages": messages,
                    "temperature": temperature,
                }
                if response_format is not None:
                    kwargs["response_format"] = response_format

                response = client.chat.completions.create(**kwargs)
                content = response.choices[0].message.content or ""
                log = usage_log.get()
                if log is not None:
                    usage = getattr(response, "usage", None)
                    log.append({"model": model_name, "tokens": getattr(usage, "total_tokens", 0) or 0})

                elapsed_ms = (time.time() - start) * 1000
                logger.info(
                    "LLM call succeeded | model=%s | attempt=%d | %.0fms | %d chars",
                    model_name, attempt + 1, elapsed_ms, len(content),
                )
                return content

            except GroqError as e:
                last_error = e
                elapsed_ms = (time.time() - start) * 1000

                status_code = getattr(e, "status_code", None)
                # In JSON mode the model sometimes produces invalid JSON, which Groq
                # reports as a 400. It is random, so asking again usually works.
                bad_json = status_code == 400 and any(
                    marker in str(e) for marker in ("json_validate_failed", "Failed to generate JSON")
                )
                is_retryable = status_code in (429, 500, 502, 503, 504) or bad_json

                if is_retryable and attempt < settings.llm_max_retries:
                    delay = settings.llm_retry_base_delay * (2 ** attempt)
                    logger.warning(
                        "LLM call failed (retryable) | model=%s | attempt=%d | status=%s | retrying in %.1fs",
                        model_name, attempt + 1, status_code, delay,
                    )
                    time.sleep(delay)
                else:
                    logger.error(
                        "LLM call failed (non-retryable or exhausted) | model=%s | attempt=%d | %.0fms | %s",
                        model_name, attempt + 1, elapsed_ms, str(e),
                    )
                    break

    raise RuntimeError(f"All LLM calls failed. Last error: {last_error}")

