"""
Neon Auth token verification for FastAPI endpoints.

Neon Auth issues short-lived EdDSA (Ed25519) JWTs and publishes the public keys
at its JWKS URL. Signature, expiry, issuer and audience are all verified.
"""

from functools import lru_cache
from urllib.parse import urlsplit

import jwt
from fastapi import HTTPException, Request

from app.config import settings
from app.utils.logging_config import get_logger

logger = get_logger(__name__)

# Tolerated clock difference between this server and the auth server.
CLOCK_SKEW_SECONDS = 60


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{settings.neon_auth_base_url}/.well-known/jwks.json")


def _decode(token: str) -> dict:
    if not settings.neon_auth_base_url:
        raise jwt.InvalidTokenError("Authentication is not configured")

    # Neon Auth uses the origin of its base URL as both issuer and audience.
    url = urlsplit(settings.neon_auth_base_url)
    origin = f"{url.scheme}://{url.netloc}"

    claims = jwt.decode(
        token,
        _jwks_client().get_signing_key_from_jwt(token).key,
        algorithms=["EdDSA"],
        issuer=origin,
        audience=origin,
        # "iat" is informational (RFC 7519): rejecting it only breaks servers with slow clocks.
        options={"require": ["exp", "sub"], "verify_iat": False},
        leeway=CLOCK_SKEW_SECONDS,
    )
    # Anonymous tokens are signed with the same keys but are not signed-in users.
    if claims.get("role") != "authenticated":
        raise jwt.InvalidTokenError("Not a signed-in user")
    return claims


def get_current_user(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    try:
        return _decode(auth_header[7:])["sub"]
    except jwt.PyJWTError as e:
        logger.warning("Rejected token: %s", e)
        raise HTTPException(status_code=401, detail="Invalid or expired token")
