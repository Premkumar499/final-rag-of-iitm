"""Unit and integration tests for Phase 3 (src/evidence)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.evidence.cleaning import clean_prose
from src.evidence.geometry import resolve_asset_path, validate_bbox
from src.evidence.numbers import extract_observations, parse_amount
from src.evidence.pipeline import run_phase3
from src.evidence.routing import route_record


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("10,08,558", "1008558"),
        ("1,234,567", "1234567"),
        ("−95.80", "-95.80"),
        ("0", "0"),
        ("—", None),
        (None, None),
    ],
)
def test_parse_amount(raw: str | None, expected: str | None) -> None:
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw", ["1,2,345", "3O0", "2021–22", "(45)", "10%"])
def test_parse_amount_rejects_uncertain(raw: str) -> None:
    with pytest.raises(ValueError, match="ambiguous_numeric_token"):
        parse_amount(raw)


def test_cleaning_preserves_lines_and_scripts() -> None:
    raw = "  தமிழ்  ₹32\r\n\r\n  −1.5% "
    cleaned = clean_prose(raw)
    assert cleaned == "தமிழ் ₹32\n\n−1.5%"
    assert clean_prose(cleaned) == cleaned


def test_extract_observations_currency_percent_and_unit() -> None:
    text = "Amount locked is ₹10,08,558 crore, growth 12.5%, executed 360 mm (Existing)."
    obs, reasons = extract_observations(text, "ev_1")
    assert reasons == []
    assert len(obs) == 3
    assert obs[0] == {"amount": "1008558", "currency": "INR", "scale": "crore", "support_id": "ev_1"}
    assert obs[1] == {"amount": "12.5", "unit": "percent", "support_id": "ev_1"}
    assert obs[2] == {"amount": "360", "unit": "mm", "qualifier": "Existing", "support_id": "ev_1"}


def test_validate_bbox_and_asset_path(tmp_path: Path) -> None:
    assert validate_bbox([10.0, 20.0, 100.0, 200.0], 595.0, 842.0) == (True, None)
    assert validate_bbox([10.0, 20.0, 600.0, 200.0], 595.0, 842.0) == (False, "bbox_out_of_bounds")
    assert validate_bbox([10.0, 20.0, float("nan"), 200.0], 595.0, 842.0) == (False, "non_finite_bbox")

    asset = tmp_path / "tables" / "t1.json"
    asset.parent.mkdir(parents=True)
    asset.write_text("{}", encoding="utf-8")

    resolved, err = resolve_asset_path("data/extracted/tables/t1.json", tmp_path)
    assert err is None
    assert resolved == asset.resolve()

    _, esc_err = resolve_asset_path("../../etc/passwd", tmp_path)
    assert esc_err == "escaping_asset_path"


def test_route_record_separates_verified_and_unverified() -> None:
    base = {"extraction_status": "success", "verification_status": "verified"}
    part, reasons = route_record(base, "ok", [], True, None, [], [], [])
    assert part == "ready"
    assert reasons == []

    unv = {"extraction_status": "success", "verification_status": "unverified"}
    part2, reasons2 = route_record(unv, "ok", [], True, None, [], [], [])
    assert part2 == "review"
    assert "verification_status_unverified" in reasons2


def test_pipeline_build_determinism_and_failure_safety(tmp_path: Path) -> None:
    in_root = tmp_path / "extracted"
    (in_root / "metadata").mkdir(parents=True)
    out_root = tmp_path / "phase_03"

    rec1 = {
        "evidence_id": "ev_1",
        "parent_region_id": "ev_1",
        "document_id": "doc_1",
        "physical_page_number": 1,
        "content_type": "text_block",
        "extracted_content": "Total ₹32 crore",
        "bbox": [10.0, 10.0, 100.0, 50.0],
        "page_width": 595.0,
        "page_height": 842.0,
        "extraction_status": "success",
        "verification_status": "verified",
    }
    ev_file = in_root / "metadata" / "evidence_records.jsonl"
    ev_file.write_text(json.dumps(rec1) + "\n", encoding="utf-8")
    (in_root / "extraction_summary.json").write_text("{}", encoding="utf-8")

    m1 = run_phase3(in_root, out_root, mode="build")
    m2 = run_phase3(in_root, out_root, mode="build")
    assert m1["ready_sha256"] == m2["ready_sha256"]
    assert m1["review_sha256"] == m2["review_sha256"]
    assert (out_root / "CURRENT").read_text(encoding="utf-8").strip() == f"runs/{m1['fingerprint']}"

    # Corrupt JSONL must fail and leave CURRENT untouched
    ev_file.write_text("{corrupt json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Corrupt JSONL"):
        run_phase3(in_root, out_root, mode="build")
    assert (out_root / "CURRENT").read_text(encoding="utf-8").strip() == f"runs/{m1['fingerprint']}"


def test_structured_json_and_table_readiness(tmp_path: Path) -> None:
    from src.evidence.context import check_visual_context
    from src.evidence.structured import structured_json_to_text

    # Valid chart JSON
    chart_p = tmp_path / "c1.json"
    chart_p.write_text(
        json.dumps({"raw_chart_table_text": "Chart IV.12\n2021-22 India 31.7\n2023-24 India 21.3"}),
        encoding="utf-8",
    )
    txt, err = structured_json_to_text(chart_p, "chart")
    assert err is None
    assert "31.7" in txt and "21.3" in txt

    # Malformed and empty JSON
    bad_p = tmp_path / "bad.json"
    bad_p.write_text("{bad", encoding="utf-8")
    assert structured_json_to_text(bad_p, "table") == (None, "malformed_structured_json")

    empty_p = tmp_path / "empty.json"
    empty_p.write_text("{}", encoding="utf-8")
    assert structured_json_to_text(empty_p, "table") == (None, "empty_structured_json")

    # Table with content_file_path but no visual_asset_path should not fail context check
    reasons = check_visual_context(
        {"content_type": "table", "content_file_path": "tables/t1.json", "visual_asset_path": None},
        set(),
    )
    assert reasons == []
