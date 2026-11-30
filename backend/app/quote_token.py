import hashlib
import json
from datetime import UTC, datetime, timedelta

import jwt

from .auth import secret


def fingerprint(payload: dict, quote: dict, customer_id: int) -> str:
    canonical = json.dumps(
        {"payload": payload, "quote": quote, "customer_id": customer_id},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def sign_quote(payload: dict, quote: dict, customer_id: int) -> str:
    return jwt.encode(
        {
            "digest": fingerprint(payload, quote, customer_id),
            "exp": datetime.now(UTC) + timedelta(minutes=15),
        },
        secret(),
        algorithm="HS256",
    )


def verify_quote(token: str, payload: dict, quote: dict, customer_id: int) -> bool:
    try:
        claims = jwt.decode(token, secret(), algorithms=["HS256"])
        return claims.get("digest") == fingerprint(payload, quote, customer_id)
    except jwt.PyJWTError:
        return False
