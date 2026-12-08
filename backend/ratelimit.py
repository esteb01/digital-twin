"""Per-visitor limits: 20 messages per hour and 500 characters per message.

Counters live in the memory bucket under ratelimit/<hour>/<key>. The key is
an HMAC of the visitor's IP with a secret salt: the IP itself is never
stored, and the counters expire with a one-day lifecycle rule.

Off when there is no S3 storage or no salt (local runs and PR evaluations).
Reads and writes are not atomic: two requests at the same instant can both
pass, which is fine for a portfolio site.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timezone
from typing import Optional

import boto3
from botocore.exceptions import ClientError

MAX_PER_HOUR = int(os.getenv("RATE_LIMIT_PER_HOUR", "20"))
MAX_CHARS = int(os.getenv("MAX_MESSAGE_CHARS", "500"))
SALT = os.getenv("RATE_LIMIT_SALT", "")
EVAL_TOKEN = os.getenv("EVAL_TOKEN", "")
BUCKET = os.getenv("S3_BUCKET", "")
ENABLED = os.getenv("USE_S3", "false").lower() == "true" and bool(SALT and BUCKET)

_s3 = boto3.client("s3") if ENABLED else None


def visitor_key(ip: str) -> str:
    return hmac.new(SALT.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


def is_eval(header_value: Optional[str]) -> bool:
    """Eval traffic proves itself with the secret token; a bare header is not enough."""
    return bool(EVAL_TOKEN) and header_value == EVAL_TOKEN


def allow(ip: Optional[str], now: Optional[datetime] = None) -> bool:
    """Count this message and say whether it is within the hourly limit."""
    if not ENABLED or not ip:
        return True
    hour = (now or datetime.now(timezone.utc)).strftime("%Y%m%d%H")
    key = f"ratelimit/{hour}/{visitor_key(ip)}"
    try:
        count = int(_s3.get_object(Bucket=BUCKET, Key=key)["Body"].read() or b"0")
    except ClientError:
        count = 0
    if count >= MAX_PER_HOUR:
        return False
    try:
        _s3.put_object(Bucket=BUCKET, Key=key, Body=str(count + 1).encode())
    except ClientError as exc:
        print(f"ratelimit: could not count ({exc})")
    return True


LIMIT_EN = "That's the limit of messages for this hour. Please come back a bit later."
LIMIT_ES = "Has llegado al límite de mensajes de esta hora. Vuelve un poco más tarde."
TOO_LONG_EN = f"Please keep your message under {MAX_CHARS} characters."
TOO_LONG_ES = f"Escribe un mensaje de menos de {MAX_CHARS} caracteres, por favor."
