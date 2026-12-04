"""
Per-user sliding-window rate limit for endpoints that spend LLM quota.

State lives in memory, so it applies per server process. Move it to Redis if the
service ever runs on more than one instance.
"""

import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException

from app.auth import get_current_user
from app.config import settings

_WINDOW_SECONDS = 60
_hits: dict[str, deque] = defaultdict(deque)


def rate_limited_user(user_id: str = Depends(get_current_user)) -> str:
    """Authenticate the caller and count this request against their limit."""
    now = time.monotonic()
    hits = _hits[user_id]
    while hits and now - hits[0] >= _WINDOW_SECONDS:
        hits.popleft()
    if len(hits) >= settings.rate_limit_per_minute:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a minute.")
    hits.append(now)
    return user_id
