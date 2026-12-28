"""Stateless package download grants."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def issue_download_token(key: str, claims: dict[str, Any]) -> str:
    payload = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
    signature = hmac.new(key.encode(), payload, hashlib.sha256).digest()
    return f"{_encode(payload)}.{_encode(signature)}"


def verify_download_token(key: str, token: str) -> dict[str, Any]:
    try:
        if len(token) > 2048:
            raise ValueError("oversized token")
        payload_part, signature_part = token.split(".", 1)
        payload = _decode(payload_part)
        signature = _decode(signature_part)
        expected = hmac.new(key.encode(), payload, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid signature")
        claims = json.loads(payload)
        if not isinstance(claims, dict) or claims.get("v") != 1:
            raise ValueError("invalid claims")
        if not isinstance(claims.get("exp"), int) or claims["exp"] <= int(time.time()):
            raise ValueError("expired token")
        return claims
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid download token") from exc
