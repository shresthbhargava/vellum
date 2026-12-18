"""
Web search through Tavily. Only short, generic queries are sent: never the
user's full text or uploaded files. Any failure returns no results, and the
caller falls back to model knowledge and says so.
"""

import httpx

from app.config import settings
from app.utils.logging_config import get_logger

logger = get_logger(__name__)

SEARCH_URL = "https://api.tavily.com/search"
MAX_QUERY_CHARS = 120


def search(query: str, max_results: int = 6) -> list[dict]:
    """Return [{title, url, content}], or [] when search is off or fails."""
    if not settings.tavily_api_key:
        return []
    try:
        response = httpx.post(
            SEARCH_URL,
            headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
            json={"query": query[:MAX_QUERY_CHARS], "max_results": max_results, "search_depth": "basic"},
            timeout=20,
        )
        response.raise_for_status()
        results = response.json().get("results", [])
    except (httpx.HTTPError, ValueError) as error:
        logger.warning("Web search failed: %s", error)
        return []
    return [
        {"title": str(r.get("title", ""))[:200], "url": r["url"], "content": str(r.get("content", ""))}
        for r in results
        if str(r.get("url", "")).startswith(("https://", "http://"))
    ]
