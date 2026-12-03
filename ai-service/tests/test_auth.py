import time
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from app import auth as auth_module


def test_asymmetric_supabase_keys(client, monkeypatch):
    """Current Supabase projects sign with ES256 and publish the public key."""
    real_key = ec.generate_private_key(ec.SECP256R1())
    jwks = SimpleNamespace(
        get_signing_key_from_jwt=lambda token: SimpleNamespace(key=real_key.public_key())
    )
    monkeypatch.setattr(auth_module, "_jwks_client", lambda: jwks)
    monkeypatch.setattr(
        auth_module, "settings",
        SimpleNamespace(supabase_url="https://x.supabase.co", supabase_jwt_secret=""),
    )
    claims = {"sub": "alice", "aud": "authenticated", "exp": int(time.time()) + 60}

    def status(key):
        token = jwt.encode(claims, key, algorithm="ES256")
        return client.get("/api/sessions", headers={"Authorization": f"Bearer {token}"}).status_code

    assert status(real_key) == 200
    assert status(ec.generate_private_key(ec.SECP256R1())) == 401
