"""Send one Langfuse trace per chat turn, as OpenTelemetry (OTLP/HTTP JSON).

Langfuse retired its old ingestion API on 16 Nov 2026; traces now go to its
OTLP endpoint. No SDK: one HTTPS POST keeps the Lambda package small.

Nothing is sent unless LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set,
and no visitor IP or headers are ever included. Failures are logged and
swallowed: tracing must never break a chat.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple


def strip_quotes(value: str) -> str:
    """Secrets pasted as "pk-lf-..." keep their quotes; Langfuse then rejects them."""
    return value.strip().strip('"').strip("'").strip()


HOST = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com").rstrip("/")
PUBLIC_KEY = strip_quotes(os.getenv("LANGFUSE_PUBLIC_KEY", ""))
SECRET_KEY = strip_quotes(os.getenv("LANGFUSE_SECRET_KEY", ""))
ENVIRONMENT = os.getenv("TWIN_ENVIRONMENT", "dev")
ENDPOINT = "/api/public/otel/v1/traces"


def enabled() -> bool:
    return bool(PUBLIC_KEY and SECRET_KEY)


_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _nanos(moment: datetime) -> str:
    # Integer microseconds, so no float rounding in span durations.
    return str((moment.astimezone(timezone.utc) - _EPOCH) // timedelta(microseconds=1) * 1000)


def _value(value) -> Dict:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, list):
        return {"arrayValue": {"values": [_value(v) for v in value]}}
    return {"stringValue": str(value)}


def _attributes(pairs: Dict) -> List[Dict]:
    return [{"key": key, "value": _value(value)} for key, value in pairs.items() if value is not None]


def build_payload(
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
) -> Dict:
    """One root span ("chat") and, when a model ran, a child generation ("answer")."""
    trace_id = secrets.token_hex(16)
    root_id = secrets.token_hex(8)
    latency_ms = int((ended - started).total_seconds() * 1000)
    # Langfuse filters only by attributes present on every span.
    shared = {
        "langfuse.session.id": session_id,
        "langfuse.trace.tags": tags,
        "langfuse.environment": ENVIRONMENT,
        "langfuse.trace.metadata.intent": intent,
    }
    spans = [
        {
            "traceId": trace_id,
            "spanId": root_id,
            "name": "chat",
            "kind": 2,  # SERVER
            "startTimeUnixNano": _nanos(started),
            "endTimeUnixNano": _nanos(ended),
            "attributes": _attributes(
                {
                    **shared,
                    "langfuse.trace.name": "chat",
                    "langfuse.observation.input": json.dumps({"message": message}, ensure_ascii=False),
                    "langfuse.observation.output": json.dumps({"response": response}, ensure_ascii=False),
                    "langfuse.trace.metadata.sources": json.dumps([s.get("source") for s in sources]),
                    "langfuse.trace.metadata.latency_ms": latency_ms,
                }
            ),
        }
    ]
    if model:  # guard and greeting replies never call a model
        tokens_in = int((usage or {}).get("inputTokens", 0))
        tokens_out = int((usage or {}).get("outputTokens", 0))
        spans.append(
            {
                "traceId": trace_id,
                "spanId": secrets.token_hex(8),
                "parentSpanId": root_id,
                "name": "answer",
                "kind": 3,  # CLIENT
                "startTimeUnixNano": _nanos(started),
                "endTimeUnixNano": _nanos(ended),
                "attributes": _attributes(
                    {
                        **shared,
                        "langfuse.observation.type": "generation",
                        "langfuse.observation.model.name": model,
                        "gen_ai.request.model": model,
                        "langfuse.observation.output": response,
                        "langfuse.observation.usage_details": json.dumps({"input": tokens_in, "output": tokens_out}),
                        "gen_ai.usage.input_tokens": tokens_in,
                        "gen_ai.usage.output_tokens": tokens_out,
                    }
                ),
            }
        )
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": _attributes({"service.name": "digital-twin"})},
                "scopeSpans": [{"scope": {"name": "digital-twin"}, "spans": spans}],
            }
        ]
    }


def send(payload: Dict, timeout: float = 3) -> Tuple[int, str]:
    """POST an OTLP payload. Returns (HTTP status, body). Raises on network errors."""
    token = base64.b64encode(f"{PUBLIC_KEY}:{SECRET_KEY}".encode()).decode()
    request = urllib.request.Request(
        f"{HOST}{ENDPOINT}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Basic {token}",
            "x-langfuse-ingestion-version": "4",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return reply.status, (reply.read() or b"").decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, (exc.read() or b"").decode("utf-8", errors="replace")


def problem(status: int, body: str) -> Optional[str]:
    """Describe a rejection, or None if Langfuse accepted every span."""
    if status == 401:
        return "HTTP 401 (check the keys: no quotes or spaces, and the region host)"
    if status >= 300:
        return f"HTTP {status}: {body[:200]}"
    try:
        partial = json.loads(body or "{}").get("partialSuccess") or {}
    except ValueError:
        return None
    if int(partial.get("rejectedSpans") or 0):
        return f"{partial['rejectedSpans']} spans rejected: {str(partial.get('errorMessage'))[:200]}"
    return None


def record_turn(**kwargs) -> None:
    if not enabled():
        return
    try:
        status, body = send(build_payload(**kwargs))
        issue = problem(status, body)
        if issue:
            print(f"langfuse: {issue}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        print(f"langfuse: not sent ({exc})")
