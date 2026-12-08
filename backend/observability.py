"""Send one Langfuse trace per chat turn, through the public ingestion API.

No SDK: a single HTTPS POST keeps the Lambda package small. Nothing is sent
unless LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set, and no visitor IP
or headers are ever included. Failures are logged and swallowed: tracing must
never break a chat.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional


def strip_quotes(value: str) -> str:
    """Secrets pasted as "pk-lf-..." keep their quotes; Langfuse then rejects them."""
    return value.strip().strip('"').strip("'").strip()


HOST = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com").rstrip("/")
PUBLIC_KEY = strip_quotes(os.getenv("LANGFUSE_PUBLIC_KEY", ""))
SECRET_KEY = strip_quotes(os.getenv("LANGFUSE_SECRET_KEY", ""))
ENVIRONMENT = os.getenv("TWIN_ENVIRONMENT", "dev")


def enabled() -> bool:
    return bool(PUBLIC_KEY and SECRET_KEY)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def build_batch(
    *,
    session_id: str,
    message: str,
    response: str,
    intent: str,
    sources: List[Dict],
    model: Optional[str],
    usage: Optional[Dict],
    started: datetime,
    ended: datetime,
    tags: List[str],
) -> List[Dict]:
    trace_id = str(uuid.uuid4())
    now = _iso(ended)
    batch = [
        {
            "id": str(uuid.uuid4()),
            "timestamp": now,
            "type": "trace-create",
            "body": {
                "id": trace_id,
                "timestamp": _iso(started),
                "name": "chat",
                "sessionId": session_id,
                "input": {"message": message},
                "output": {"response": response},
                "metadata": {
                    "intent": intent,
                    "sources": [s.get("source") for s in sources],
                    "latency_ms": int((ended - started) / timedelta(milliseconds=1)),
                },
                "tags": tags,
                "environment": ENVIRONMENT,
            },
        }
    ]
    if model:  # guard and greeting replies never call a model
        tokens_in = int((usage or {}).get("inputTokens", 0))
        tokens_out = int((usage or {}).get("outputTokens", 0))
        batch.append(
            {
                "id": str(uuid.uuid4()),
                "timestamp": now,
                "type": "generation-create",
                "body": {
                    "id": str(uuid.uuid4()),
                    "traceId": trace_id,
                    "name": "answer",
                    "model": model,
                    "startTime": _iso(started),
                    "endTime": _iso(ended),
                    "output": response,
                    "usageDetails": {"input": tokens_in, "output": tokens_out},
                    "environment": ENVIRONMENT,
                },
            }
        )
    return batch


def record_turn(**kwargs) -> None:
    if not enabled():
        return
    try:
        batch = build_batch(**kwargs)
        token = base64.b64encode(f"{PUBLIC_KEY}:{SECRET_KEY}".encode()).decode()
        request = urllib.request.Request(
            f"{HOST}/api/public/ingestion",
            data=json.dumps({"batch": batch}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Basic {token}"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=3) as reply:
            # 207 means "received", but each event can still be rejected.
            body = json.loads(reply.read() or b"{}")
            for error in body.get("errors") or []:
                print(f"langfuse: event rejected ({error.get('status')}): {str(error.get('message'))[:200]}")
    except urllib.error.HTTPError as exc:
        hint = " (check the keys: no quotes or spaces, and the region host)" if exc.code == 401 else ""
        print(f"langfuse: HTTP {exc.code}{hint}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        print(f"langfuse: not sent ({exc})")

