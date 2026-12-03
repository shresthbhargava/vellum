"""
Supabase JWT verification for FastAPI endpoints.

The signature, expiry and audience of every token are verified. Supabase projects
sign tokens either with asymmetric keys (published at the JWKS URL) or with the
legacy shared HS256 secret; both are supported.
"""

from functools import lru_cache

import jwt
from fastapi import HTTPException, Request

from app.config import settings
from app.utils.logging_config import get_logger

logger = get_logger(__name__)


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{settings.supabase_url}/auth/v1/.well-known/jwks.json")


def _decode(token: str) -> dict:
    algorithm = jwt.get_unverified_header(token).get("alg")
    options = {"require": ["exp", "sub"]}

    if algorithm == "HS256" and settings.supabase_jwt_secret:
        key = settings.supabase_jwt_secret
    elif algorithm in ("ES256", "RS256") and settings.supabase_url:
        key = _jwks_client().get_signing_key_from_jwt(token).key
    else:
        raise jwt.InvalidTokenError("Unsupported or unconfigured signing algorithm")

    return jwt.decode(
        token, key, algorithms=[algorithm], audience="authenticated", options=options
    )


def get_current_user(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    try:
        return _decode(auth_header[7:])["sub"]
    except jwt.PyJWTError as e:
        logger.warning("Rejected token: %s", e)
        raise HTTPException(status_code=401, detail="Invalid or expired token")
