"""Unit and integration tests for Phase 4 (src/chunking)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.chunking.pipeline import run_phase4
from src.chunking.splitters import split_text_with_spans, validate_experiment_config


def test_validate_experiment_config() -> None:
    validate_experiment_config({"id": "c1", "strategy": "character", "size": 100, "overlap": 20})
    with pytest.raises(ValueError, match="Unsupported strategy"):
        validate_experiment_config({"id": "c2", "strategy": "unknown", "size": 100, "overlap": 0})
    with pytest.raises(ValueError, match="Invalid overlap"):
        validate_experiment_config({"id": "c3", "strategy": "character", "size": 100, "overlap": 100})


def test_split_text_with_spans_exact_offsets() -> None:
    text = "abcdefghij"
    spans = split_text_with_spans(text, "character", size=4, overlap=1)
    assert spans == [(0, 4, "abcd"), (3, 7, "defg"), (6, 10, "ghij")]
    for start, end, sub in spans:
        assert text[start:end] == sub


def test_phase4_pipeline_end_to_end(tmp_path: Path) -> None:
    p3_root = tmp_path / "phase_03"
    run_dir = p3_root / "runs" / "fp123"
    run_dir.mkdir(parents=True)
    (p3_root / "CURRENT").write_text("runs/fp123\n", encoding="utf-8")
    (run_dir / "COMPLETE").write_text("fp123\n", encoding="utf-8")
    (run_dir / "manifest.json").write_text(json.dumps({"fingerprint": "fp123"}), encoding="utf-8")

    ready_rec = {
        "evidence_id": "ev_1",
        "clean_text": "First sentence. Second sentence. Third sentence.",
        "observations": [],
        "partition": "ready",
        "reasons": [],
        "source": {
            "evidence_id": "ev_1",
            "document_id": "doc_1",
            "physical_page_number": 1,
            "printed_page_number": "1",
            "content_type": "text_block",
            "bbox": [10.0, 10.0, 100.0, 50.0],
        },
    }
    (run_dir / "ready.jsonl").write_text(json.dumps(ready_rec) + "\n", encoding="utf-8")

    cfg = {
        "phase3_root": str(p3_root),
        "output_root": str(tmp_path / "phase_04"),
        "experiments": [
            {"id": "chars_20_0", "strategy": "character", "size": 20, "overlap": 0},
            {"id": "chars_20_5", "strategy": "character", "size": 20, "overlap": 5},
            {"id": "hier_15_30", "strategy": "hierarchical", "size": 15, "parent_size": 30, "overlap": 0},
            {"id": "sem_30", "strategy": "semantic", "size": 30, "overlap": 0},
        ],
    }
    summary = run_phase4(cfg)
    assert summary["ready_units_count"] == 1
    assert len(summary["experiments"]) == 4
    assert summary["experiments"][0]["chunk_count"] == 3
    assert summary["experiments"][1]["chunk_count"] == 3
    assert summary["experiments"][2]["chunk_count"] >= 2
    assert summary["experiments"][3]["chunk_count"] >= 1
