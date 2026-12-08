"""Publish an eval report to the site bucket for the /evals page.

Uploads evals/latest.json (full report) and appends a compact entry to
evals/history.json (last 52 runs). Only main / weekly runs call this.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HISTORY_LIMIT = 52


def history_entry(report: dict) -> dict:
    s = report["summary"]
    return {
        "run_at": report["run_at"],
        "commit": report["commit"],
        "overall": s["overall"],
        "passed": s["passed"],
        "total": s["total"],
        "gate_passed": s["gate"]["passed"],
        "by_category": {k: v["rate"] for k, v in s["by_category"].items()},
    }


def append_history(history: list[dict], report: dict, limit: int = HISTORY_LIMIT) -> list[dict]:
    return (history + [history_entry(report)])[-limit:]


def main() -> None:
    import boto3
    from botocore.exceptions import ClientError

    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default="eval-report.json")
    parser.add_argument("--bucket", required=True)
    args = parser.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    s3 = boto3.client("s3")
    try:
        body = s3.get_object(Bucket=args.bucket, Key="evals/history.json")["Body"].read()
        history = json.loads(body)
    except ClientError:
        history = []

    history = append_history(history, report)
    for key, data in (("evals/latest.json", report), ("evals/history.json", history)):
        s3.put_object(
            Bucket=args.bucket,
            Key=key,
            Body=json.dumps(data, ensure_ascii=False).encode("utf-8"),
            ContentType="application/json",
            CacheControl="no-cache",
        )
    print(f"Published {len(history)} history entries to s3://{args.bucket}/evals/")


if __name__ == "__main__":
    main()
