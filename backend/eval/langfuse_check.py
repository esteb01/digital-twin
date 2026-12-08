"""Send one test trace with the same code as the Lambda and print Langfuse's raw answer.

Run by the "Langfuse check" workflow with the repo secrets. Exit 1 if Langfuse
rejects the request or any event.
"""

import base64
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import observability  # noqa: E402


def main() -> int:
    if not observability.enabled():
        print("LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY are not set.")
        return 1
    print(f"host={observability.HOST} public_key_prefix={observability.PUBLIC_KEY[:7]} secret_key_prefix={observability.SECRET_KEY[:7]}")
    started = datetime.now()
    batch = observability.build_batch(
        session_id="langfuse-check",
        message="Langfuse check from GitHub Actions",
        response="ok",
        intent="other",
        sources=[],
        model="eu.amazon.nova-lite-v1:0",
        usage={"inputTokens": 1, "outputTokens": 1},
        started=started,
        ended=started + timedelta(milliseconds=10),
        tags=["check"],
    )
    token = base64.b64encode(f"{observability.PUBLIC_KEY}:{observability.SECRET_KEY}".encode()).decode()
    request = urllib.request.Request(
        f"{observability.HOST}/api/public/ingestion",
        data=json.dumps({"batch": batch}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Basic {token}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            body = reply.read().decode()
            print(f"HTTP {reply.status}: {body[:1000]}")
            return 1 if json.loads(body or "{}").get("errors") else 0
    except urllib.error.HTTPError as exc:
        print(f"HTTP {exc.code}: {exc.read().decode()[:1000]}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
