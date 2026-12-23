"""CLI to fetch LangSmith traces, runs, feedback, and summary metrics."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.observability.langsmith_client import (
    fetch_feedback,
    fetch_runs,
    fetch_trace,
    summarize_runs_and_feedback,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch LangSmith traces, runs, and feedback for observability"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_runs = sub.add_parser("runs", help="Fetch runs / root traces")
    p_runs.add_argument("--project", type=str, default=None)
    p_runs.add_argument("--limit", type=int, default=50)
    p_runs.add_argument("--hours", type=float, default=None)
    p_runs.add_argument("--all-runs", action="store_true", help="Include child runs")
    p_runs.add_argument("--errors-only", action="store_true")
    p_runs.add_argument("--output", type=Path, default=None)

    p_trace = sub.add_parser("trace", help="Fetch full run tree for one trace_id")
    p_trace.add_argument("trace_id", type=str)
    p_trace.add_argument("--project", type=str, default=None)
    p_trace.add_argument("--output", type=Path, default=None)

    p_fb = sub.add_parser("feedback", help="Fetch feedback entries")
    p_fb.add_argument("--run-id", action="append", dest="run_ids", default=None)
    p_fb.add_argument("--key", action="append", dest="keys", default=None)
    p_fb.add_argument("--limit", type=int, default=100)
    p_fb.add_argument("--output", type=Path, default=None)

    p_sum = sub.add_parser("summary", help="Fetch recent runs + feedback and compute summary stats")
    p_sum.add_argument("--project", type=str, default=None)
    p_sum.add_argument("--limit", type=int, default=50)
    p_sum.add_argument("--hours", type=float, default=None)
    p_sum.add_argument("--output", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.command == "runs":
            payload = fetch_runs(
                project_name=args.project,
                is_root=None if args.all_runs else True,
                limit=args.limit,
                hours=args.hours,
                error_only=args.errors_only,
            )
        elif args.command == "trace":
            payload = fetch_trace(args.trace_id, project_name=args.project)
        elif args.command == "feedback":
            payload = fetch_feedback(
                run_ids=args.run_ids,
                feedback_keys=args.keys,
                limit=args.limit,
            )
        else:
            runs = fetch_runs(
                project_name=args.project,
                is_root=True,
                limit=args.limit,
                hours=args.hours,
            )
            run_ids = [r["id"] for r in runs if r.get("id")]
            fb = fetch_feedback(run_ids=run_ids, limit=max(100, args.limit * 2)) if run_ids else []
            payload = summarize_runs_and_feedback(runs, fb)
    except Exception as exc:
        print(f"LangSmith fetch failed: {exc}", file=sys.stderr)
        return 1

    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
