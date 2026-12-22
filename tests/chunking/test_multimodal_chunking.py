"""Tests for Phase 4 multimodal content resolution and serializers."""

from __future__ import annotations

import json
from pathlib import Path

from src.chunking.content_resolver import resolve_unit_content
from src.chunking.pipeline import run_phase4
from src.chunking.serializers.chart_serializer import serialize_chart
from src.chunking.serializers.table_serializer import serialize_table


def test_table_serializer_preserves_headers_zero_and_missing() -> None:
    table = {
        "table_id": "t1",
        "caption": "Government Expenditure",
        "headers": ["Year", "Expenditure"],
        "rows": [
            ["2022", "0"],
            ["2023", ""],
            ["2024", "₹10,08,558 crore"],
        ],
    }
    blocks = serialize_table(table, max_chars=500)
    assert len(blocks) == 1
    text = blocks[0]["text"]
    assert "Government Expenditure" in text
    assert "Year: 2022 | Expenditure: 0" in text
    assert "Year: 2023 | Expenditure: missing" in text
    assert "₹10,08,558 crore" in text


def test_table_serializer_splits_large_tables_with_repeated_headers() -> None:
    table = {
        "table_id": "t2",
        "caption": "Large Table",
        "headers": ["ColA", "ColB"],
        "rows": [[f"r{i}", str(i * 10)] for i in range(20)],
    }
    blocks = serialize_table(table, max_chars=150)
    assert len(blocks) > 1
    for b in blocks:
        assert "Large Table" in b["text"]
        assert "Headers: ColA | ColB" in b["text"]


def test_chart_serializer_preserves_labels_and_series() -> None:
    chart = {
        "chart_title": "Annual Agricultural Production",
        "chart_type": "bar",
        "units": "million tonnes",
        "x_axis_labels": ["2021", "2022"],
        "series_data": {"Onion": [28.5, 31.7]},
    }
    blocks = serialize_chart(chart, max_chars=500)
    assert len(blocks) == 1
    text = blocks[0]["text"]
    assert "Annual Agricultural Production" in text
    assert "million tonnes" in text
    assert "Onion: [28.5, 31.7]" in text


def test_content_resolver_handles_missing_and_corrupt_files(tmp_path: Path) -> None:
    unit_missing = {
        "evidence_id": "ev_miss",
        "clean_text": "",
        "source": {
            "content_type": "table",
            "content_file_path": "data/extracted/tables/does_not_exist.json",
        },
    }
    res = resolve_unit_content(unit_missing, extracted_root=tmp_path)
    assert res.outcome == "unresolved"
    assert res.unresolved_reason == "missing_content_file"

    bad_file = tmp_path / "charts" / "bad.json"
    bad_file.parent.mkdir(parents=True)
    bad_file.write_text("{bad json", encoding="utf-8")
    unit_bad = {
        "evidence_id": "ev_bad",
        "clean_text": "",
        "source": {
            "content_type": "chart",
            "content_file_path": "data/extracted/charts/bad.json",
        },
    }
    res_bad = resolve_unit_content(unit_bad, extracted_root=tmp_path)
    assert res_bad.outcome == "unresolved"
    assert res_bad.unresolved_reason == "invalid_structured_json"


def test_phase4_multimodal_end_to_end_and_determinism(tmp_path: Path) -> None:
    p3_root = tmp_path / "phase_03"
    run_dir = p3_root / "runs" / "fp1"
    run_dir.mkdir(parents=True)
    ext_root = tmp_path / "extracted"
    (ext_root / "tables").mkdir(parents=True)
    (ext_root / "images").mkdir(parents=True)

    (ext_root / "tables" / "t1.json").write_text(
        json.dumps({"table_id": "t1", "headers": ["Year", "Val"], "rows": [["2024", "100"]]}),
        encoding="utf-8",
    )
    (ext_root / "images" / "fig1.png").write_bytes(b"PNG")

    (p3_root / "CURRENT").write_text("runs/fp1\n", encoding="utf-8")
    (run_dir / "COMPLETE").write_text("fp1\n", encoding="utf-8")
    (run_dir / "manifest.json").write_text(
        json.dumps({"fingerprint": "fp1", "input_root": str(ext_root)}), encoding="utf-8"
    )

    records = [
        {
            "evidence_id": "ev_text",
            "clean_text": "Plain text block.",
            "partition": "ready",
            "source": {"evidence_id": "ev_text", "document_id": "d1", "physical_page_number": 1, "content_type": "text_block"},
        },
        {
            "evidence_id": "ev_table",
            "clean_text": None,
            "partition": "ready",
            "source": {"evidence_id": "ev_table", "document_id": "d1", "physical_page_number": 2, "content_type": "table", "content_file_path": "data/extracted/tables/t1.json"},
        },
        {
            "evidence_id": "ev_fig",
            "clean_text": None,
            "partition": "ready",
            "source": {"evidence_id": "ev_fig", "document_id": "d1", "physical_page_number": 3, "content_type": "figure", "visual_asset_path": "data/extracted/images/fig1.png"},
        },
    ]
    (run_dir / "ready.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    cfg = {
        "phase3_root": str(p3_root),
        "output_root": str(tmp_path / "phase_04"),
        "extracted_root": str(ext_root),
        "experiments": [{"id": "semantic_tfidf", "strategy": "semantic", "size": 1200, "overlap": 0}],
    }
    s1 = run_phase4(cfg)
    s2 = run_phase4(cfg)
    assert s1["experiments"][0]["chunk_count"] == 2
    assert s1["experiments"][0]["visual_only_count"] == 1
    assert s1["experiments"][0]["unresolved_count"] == 0
    assert s1["experiments"][0]["chunks_sha256"] == s2["experiments"][0]["chunks_sha256"]
