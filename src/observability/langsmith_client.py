"""Programmatic client helpers to fetch LangSmith traces, runs, and feedback."""

from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def _iso(val: Any) -> str | None:
    if isinstance(val, datetime):
        return val.isoformat()
    return str(val) if val is not None else None


def _str_or_none(val: Any) -> str | None:
    return str(val) if val is not None else None


def _get_default_project(project_name: str | None = None) -> str | None:
    return (
        project_name
        or os.environ.get("LANGSMITH_PROJECT")
        or os.environ.get("LANGCHAIN_PROJECT")
        or None
    )


def build_langsmith_client(
    api_key: str | None = None,
    api_url: str | None = None,
) -> Any:
    """Create a LangSmith Client using env vars or explicit overrides."""
    from langsmith import Client

    key = (
        api_key
        or os.environ.get("LANGSMITH_API_KEY")
        or os.environ.get("LANGCHAIN_API_KEY")
    )
    if not key:
        raise ValueError(
            "LANGSMITH_API_KEY (or LANGCHAIN_API_KEY) is not set in environment or .env"
        )
    url = (
        api_url
        or os.environ.get("LANGSMITH_ENDPOINT")
        or os.environ.get("LANGCHAIN_ENDPOINT")
    )
    kwargs: dict[str, Any] = {"api_key": key}
    if url:
        kwargs["api_url"] = url
    return Client(**kwargs)


def serialize_run(run: Any) -> dict[str, Any]:
    """Convert a LangSmith Run object into a JSON-serializable dict."""
    start = getattr(run, "start_time", None)
    end = getattr(run, "end_time", None)
    latency_ms: float | None = None
    if isinstance(start, datetime) and isinstance(end, datetime):
        latency_ms = round((end - start).total_seconds() * 1000.0, 2)

    extra = getattr(run, "extra", None) or {}
    metadata = extra.get("metadata") if isinstance(extra, dict) else None
    return {
        "id": _str_or_none(getattr(run, "id", None)),
        "trace_id": _str_or_none(getattr(run, "trace_id", None)),
        "parent_run_id": _str_or_none(getattr(run, "parent_run_id", None)),
        "name": getattr(run, "name", None),
        "run_type": getattr(run, "run_type", None),
        "status": getattr(run, "status", None),
        "error": getattr(run, "error", None),
        "start_time": _iso(start),
        "end_time": _iso(end),
        "latency_ms": latency_ms,
        "total_tokens": getattr(run, "total_tokens", None),
        "prompt_tokens": getattr(run, "prompt_tokens", None),
        "completion_tokens": getattr(run, "completion_tokens", None),
        "inputs": getattr(run, "inputs", None),
        "outputs": getattr(run, "outputs", None),
        "tags": list(getattr(run, "tags", None) or []),
        "metadata": metadata,
    }


def serialize_feedback(fb: Any) -> dict[str, Any]:
    """Convert a LangSmith Feedback object into a JSON-serializable dict."""
    return {
        "id": _str_or_none(getattr(fb, "id", None)),
        "run_id": _str_or_none(getattr(fb, "run_id", None)),
        "key": getattr(fb, "key", None),
        "score": getattr(fb, "score", None),
        "value": getattr(fb, "value", None),
        "comment": getattr(fb, "comment", None),
        "correction": getattr(fb, "correction", None),
        "created_at": _iso(getattr(fb, "created_at", None)),
    }


def fetch_runs(
    project_name: str | None = None,
    *,
    is_root: bool | None = True,
    limit: int = 50,
    hours: float | None = None,
    error_only: bool = False,
    filter_query: str | None = None,
    client: Any | None = None,
) -> list[dict[str, Any]]:
    """Fetch LangSmith runs (root traces by default) as JSON-serializable dicts."""
    ls_client = client or build_langsmith_client()
    kwargs: dict[str, Any] = {"limit": limit}
    proj = _get_default_project(project_name)
    if proj:
        kwargs["project_name"] = proj
    if is_root is not None:
        kwargs["is_root"] = is_root
    if hours is not None:
        kwargs["start_time"] = datetime.now(timezone.utc) - timedelta(hours=hours)
    if error_only:
        kwargs["error"] = True
    if filter_query:
        kwargs["filter"] = filter_query

    return [serialize_run(r) for r in ls_client.list_runs(**kwargs)]


def fetch_trace(
    trace_id: str,
    project_name: str | None = None,
    *,
    client: Any | None = None,
) -> dict[str, Any]:
    """Fetch all runs belonging to a single trace_id ordered by start_time."""
    ls_client = client or build_langsmith_client()
    kwargs: dict[str, Any] = {"trace_id": trace_id}
    proj = _get_default_project(project_name)
    if proj:
        kwargs["project_name"] = proj

    runs = [serialize_run(r) for r in ls_client.list_runs(**kwargs)]
    runs.sort(key=lambda r: (r.get("start_time") or "", r.get("id") or ""))
    root = next((r for r in runs if r.get("parent_run_id") is None), runs[0] if runs else None)
    return {
        "trace_id": trace_id,
        "run_count": len(runs),
        "root_run": root,
        "runs": runs,
    }


def fetch_feedback(
    run_ids: list[str] | None = None,
    feedback_keys: list[str] | None = None,
    *,
    limit: int = 100,
    client: Any | None = None,
) -> list[dict[str, Any]]:
    """Fetch LangSmith feedback entries filtered optionally by run_ids or keys."""
    ls_client = client or build_langsmith_client()
    kwargs: dict[str, Any] = {"limit": limit}
    if run_ids:
        kwargs["run_ids"] = run_ids
    if feedback_keys:
        kwargs["feedback_key"] = feedback_keys

    return [serialize_feedback(fb) for fb in ls_client.list_feedback(**kwargs)]


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, math.ceil(pct * len(ordered)) - 1))
    return round(ordered[rank], 2)


def summarize_runs_and_feedback(
    runs: list[dict[str, Any]],
    feedback: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute latency, error rate, token totals, and feedback averages."""
    total = len(runs)
    errors = sum(1 for r in runs if r.get("error") or r.get("status") == "error")
    latencies = [float(r["latency_ms"]) for r in runs if r.get("latency_ms") is not None]
    total_tokens = sum(int(r.get("total_tokens") or 0) for r in runs)

    fb_scores_by_key: dict[str, list[float]] = {}
    for fb in feedback or []:
        key = fb.get("key")
        score = fb.get("score")
        if key and isinstance(score, (int, float)):
            fb_scores_by_key.setdefault(key, []).append(float(score))

    feedback_summary = {
        k: {
            "count": len(vals),
            "mean": round(sum(vals) / len(vals), 4),
            "min": round(min(vals), 4),
            "max": round(max(vals), 4),
        }
        for k, vals in sorted(fb_scores_by_key.items())
    }

    return {
        "total_runs": total,
        "error_count": errors,
        "error_rate": round(errors / total, 4) if total else 0.0,
        "latency_ms": {
            "avg": round(sum(latencies) / len(latencies), 2) if latencies else None,
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
        },
        "total_tokens": total_tokens,
        "feedback_count": len(feedback or []),
        "feedback_by_key": feedback_summary,
    }
