"""Small HS256 token helpers for the local demo's role-based API access."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def issue_token(username: str, role: str, secret: str, lifetime_seconds: int = 3600) -> str:
    if not secret:
        raise ValueError("JWT signing secret must not be empty")
    header = _b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64encode(
        json.dumps(
            {"sub": username, "role": role, "exp": int(time.time()) + lifetime_seconds},
            separators=(",", ":"),
        ).encode()
    )
    signature = hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64encode(signature)}"


def decode_token(token: str, secret: str) -> dict[str, Any]:
    try:
        header_part, payload_part, signature_part = token.split(".")
        header = json.loads(_b64decode(header_part))
        payload = json.loads(_b64decode(payload_part))
        signature = _b64decode(signature_part)
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid bearer token") from exc
    if header.get("alg") != "HS256":
        raise ValueError("Unsupported bearer token algorithm")
    expected = hmac.new(
        secret.encode(), f"{header_part}.{payload_part}".encode(), hashlib.sha256
    ).digest()
    if not hmac.compare_digest(signature, expected):
        raise ValueError("Invalid bearer token signature")
    if not isinstance(payload.get("exp"), int) or payload["exp"] <= int(time.time()):
        raise ValueError("Bearer token has expired")
    if payload.get("role") not in {"executive", "operations"} or not payload.get("sub"):
        raise ValueError("Bearer token claims are invalid")
    return payload
