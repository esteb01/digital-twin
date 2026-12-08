"""Send one test trace with the same code as the Lambda and print Langfuse's raw answer.

Run by the "Langfuse check" workflow with the repo secrets. Exit 1 if Langfuse
rejects the request or any span.
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import observability  # noqa: E402


def main() -> int:
    if not observability.enabled():
        print("LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY are not set.")
        return 1
    print(f"host={observability.HOST}{observability.ENDPOINT} keys={observability.PUBLIC_KEY[:7]}… / {observability.SECRET_KEY[:7]}…")
    started = datetime.now()
    payload = observability.build_payload(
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
    status, body = observability.send(payload, timeout=10)
    print(f"HTTP {status}: {body[:1000]}")
    issue = observability.problem(status, body)
    if issue:
        print(f"Rejected: {issue}")
        return 1
    print("Accepted: look for a trace tagged 'check' in Langfuse.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
