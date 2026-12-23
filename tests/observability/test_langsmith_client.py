"""Offline unit tests for LangSmith observability helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from src.observability.langsmith_client import (
    fetch_feedback,
    fetch_runs,
    fetch_trace,
    summarize_runs_and_feedback,
)


def _make_run(run_id: str, trace_id: str, parent_id: str | None, start_s: int, end_s: int, error: str | None = None, tokens: int = 100):
    return SimpleNamespace(
        id=run_id,
        trace_id=trace_id,
        parent_run_id=parent_id,
        name=f"run_{run_id}",
        run_type="chain",
        status="error" if error else "success",
        error=error,
        start_time=datetime(2026, 12, 23, 0, 0, start_s, tzinfo=timezone.utc),
        end_time=datetime(2026, 12, 23, 0, 0, end_s, tzinfo=timezone.utc),
        total_tokens=tokens,
        prompt_tokens=60,
        completion_tokens=40,
        inputs={"query": "test"},
        outputs={"answer": "ok"},
        tags=["rag"],
        extra={"metadata": {"phase": 10}},
    )


class _FakeClient:
    def __init__(self) -> None:
        self.last_runs_kwargs = None
        self.last_fb_kwargs = None

    def list_runs(self, **kwargs):
        self.last_runs_kwargs = kwargs
        if kwargs.get("trace_id") == "t1":
            return [
                _make_run("r2", "t1", "r1", 2, 5, tokens=50),
                _make_run("r1", "t1", None, 0, 6, tokens=150),
            ]
        return [
            _make_run("r1", "t1", None, 0, 2, tokens=100),
            _make_run("r2", "t2", None, 10, 14, error="rate_limit", tokens=50),
        ]

    def list_feedback(self, **kwargs):
        self.last_fb_kwargs = kwargs
        return [
            SimpleNamespace(
                id="fb1",
                run_id="r1",
                key="correctness",
                score=1.0,
                value="good",
                comment="exact",
                correction=None,
                created_at=datetime(2026, 12, 23, 0, 1, 0, tzinfo=timezone.utc),
            ),
            SimpleNamespace(
                id="fb2",
                run_id="r2",
                key="correctness",
                score=0.0,
                value="bad",
                comment="missed",
                correction=None,
                created_at=datetime(2026, 12, 23, 0, 2, 0, tzinfo=timezone.utc),
            ),
        ]


def test_fetch_runs_trace_feedback_and_summary() -> None:
    client = _FakeClient()

    runs = fetch_runs(project_name="my-proj", limit=10, client=client)
    assert len(runs) == 2
    assert client.last_runs_kwargs["project_name"] == "my-proj"
    assert runs[0]["latency_ms"] == 2000.0
    assert runs[1]["error"] == "rate_limit"

    trace = fetch_trace("t1", project_name="my-proj", client=client)
    assert trace["run_count"] == 2
    assert trace["root_run"]["id"] == "r1"
    assert [r["id"] for r in trace["runs"]] == ["r1", "r2"]

    fb = fetch_feedback(run_ids=["r1", "r2"], feedback_keys=["correctness"], client=client)
    assert len(fb) == 2
    assert client.last_fb_kwargs["run_ids"] == ["r1", "r2"]
    assert client.last_fb_kwargs["feedback_key"] == ["correctness"]

    summary = summarize_runs_and_feedback(runs, fb)
    assert summary["total_runs"] == 2
    assert summary["error_count"] == 1
    assert summary["error_rate"] == 0.5
    assert summary["total_tokens"] == 150
    assert summary["latency_ms"] == {"avg": 3000.0, "p50": 2000.0, "p95": 4000.0}
    assert summary["feedback_by_key"]["correctness"]["mean"] == 0.5
