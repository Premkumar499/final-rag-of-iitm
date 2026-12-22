"""Unit and integration tests for Phase 2 content detection and multimodal extraction."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import MagicMock

import pdfplumber
import pypdfium2 as pdfium
import pytest

from src.extraction.chandra_client import (
    ChandraAPIError,
    ChandraClient,
    normalize_chandra_ocr_blocks,
)
from src.extraction.chart_extractor import ChartExtractor
from src.extraction.config import ChandraConfig
from src.extraction.coordinates import (
    clamp_bbox,
    crop_local_to_full_image_px,
    image_px_to_pdf_pt_tl,
    pdf_pt_tl_to_normalized,
    pdfium_bottom_left_to_top_left,
)
from src.extraction.extraction_router import ExtractionRouter, map_layout_label
from src.extraction.layout_detector import DetectedRegion
from src.extraction.ocr_extractor import OCRExtractor, match_ocr_blocks_to_bbox
from src.extraction.pipeline import ExtractionPipeline, verify_phase1_artifacts
from src.extraction.table_extractor import TableExtractor, parse_html_table
from src.extraction.text_extractor import extract_native_text_in_bbox
from src.inspection.pdf_inspector import inspect_dataset


def _build_pdf_with_text_and_table(path: Path) -> None:
    """Create a minimal valid PDF with native text and a ruled table."""
    stream = (
        b"BT /F1 12 Tf 72 720 Td (Annual Financial Summary) Tj ET\n"
        # Draw a simple 2x2 grid for pdfplumber table detection
        b"1 w 72 600 m 372 600 l S\n"
        b"72 570 m 372 570 l S\n"
        b"72 540 m 372 540 l S\n"
        b"72 600 m 72 540 l S\n"
        b"222 600 m 222 540 l S\n"
        b"372 600 m 372 540 l S\n"
        b"BT /F1 10 Tf 80 580 Td (Year) Tj ET\n"
        b"BT /F1 10 Tf 230 580 Td (Amount) Tj ET\n"
        b"BT /F1 10 Tf 80 550 Td (2025) Tj ET\n"
        b"BT /F1 10 Tf 230 550 Td (100) Tj ET\n"
    )
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objs, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    path.write_bytes(bytes(out))


# 1. Coordinate transformations
def test_coordinate_transformations() -> None:
    pt = image_px_to_pdf_pt_tl([150, 300, 450, 600], img_width=1200, img_height=1600, page_width_pt=600.0, page_height_pt=800.0)
    assert pt == [75.0, 150.0, 225.0, 300.0]

    norm = pdf_pt_tl_to_normalized(pt, 600.0, 800.0)
    assert norm == [0.125, 0.1875, 0.375, 0.375]

    full_px = crop_local_to_full_image_px([10, 20, 50, 80], (100.0, 200.0))
    assert full_px == [110.0, 220.0, 150.0, 280.0]

    tl = pdfium_bottom_left_to_top_left([72, 700, 200, 740], 612.0, 792.0)
    assert tl == [72.0, 52.0, 200.0, 92.0]

    assert clamp_bbox([-5, 10, 700, 5], 612.0, 792.0) == [0.0, 5.0, 612.0, 10.0]


# 2. Extraction router decisions & label mapping
def test_extraction_router_decisions() -> None:
    router = ExtractionRouter()
    assert map_layout_label("paragraph_title") == "section_heading"
    assert map_layout_label("table") == "table"
    assert map_layout_label("chart") == "chart"
    assert map_layout_label("nonexistent_label") == "unknown"

    d1 = router.route("text_block", page_has_native_text=True, region_has_native_text=True)
    assert d1.primary_method == "pdfium_text"
    assert d1.fallback_method == "paddleocr"

    d2 = router.route("text_block", page_has_native_text=False)
    assert d2.primary_method == "paddleocr"

    d3 = router.route("table", page_has_native_text=True)
    assert d3.primary_method == "pdfplumber_table"
    assert d3.fallback_method == "pp_structure_table"

    d4 = router.route("table", page_has_native_text=False)
    assert d4.primary_method == "pp_structure_table"

    d5 = router.route("chart", page_has_native_text=True)
    assert d5.primary_method == "pp_chart2table"
    assert d5.fallback_method == "paddleocr_chart_fallback"

    d6 = router.route("figure", page_has_native_text=True)
    assert d6.primary_method == "preserve_image"

    d7 = router.route("blank", page_has_native_text=False)
    assert d7.primary_method == "skip_blank"


# 3 & 5. Native PDF text extraction and native table extraction (pdfplumber)
def test_native_text_and_table_extraction(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    _build_pdf_with_text_and_table(pdf_path)

    doc = pdfium.PdfDocument(str(pdf_path))
    page = doc[0]
    w, h = page.get_size()
    res = extract_native_text_in_bbox(page, None, float(w), float(h))
    page.close()
    doc.close()

    assert res["status"] == "success"
    assert "Annual Financial Summary" in res["text"]
    assert res["bbox_pt_tl"] is not None

    tbl_ext = TableExtractor()
    with pdfplumber.open(str(pdf_path)) as pdoc:
        ppage = pdoc.pages[0]
        tbl = tbl_ext.extract_native_table(
            plumber_page=ppage,
            table_id="doc_test_p0001_r001",
            document_id="doc_test",
            filename="sample.pdf",
            physical_page_number=1,
            bbox_pt_tl=None,
            page_width_pt=float(ppage.width),
            page_height_pt=float(ppage.height),
        )
    assert tbl["status"] == "success"
    assert tbl["headers"] == ["Year", "Amount"]
    assert tbl["rows"] == [["2025", "100"]]


# 4 & 6. Scanned text OCR & scanned table extraction (unit tests with mocked ChandraClient)
def test_ocr_and_scanned_table_mocked(tmp_path: Path) -> None:
    img_path = tmp_path / "crop.png"
    img_path.write_bytes(b"fake_png")

    mock_client = MagicMock()
    mock_client.config = ChandraConfig(
        ocr_provider="chandra",
        api_key="test_key",
        api_url="https://www.datalab.to/api/v1/convert",
        ocr_mode="balanced",
        table_mode="accurate",
        chart_mode="accurate",
        max_concurrent_requests=2,
    )
    mock_client.convert_image.return_value = {
        "status": "complete",
        "success": True,
        "json": {
            "children": [
                {
                    "block_type": "Page",
                    "children": [
                        {"block_type": "Text", "text": "Total Revenue", "bbox": [10, 20, 100, 40]},
                        {"block_type": "Text", "html": "<p>123.45</p>", "bbox": [10, 50, 80, 70]},
                    ],
                }
            ]
        },
    }

    ocr = OCRExtractor(client=mock_client)
    ocr_res = ocr.extract_from_image(
        image_path=img_path,
        region_id="doc1_p0001_r001",
        filename="scan.pdf",
        physical_page_number=1,
        img_width=1000,
        img_height=1000,
        page_width_pt=500.0,
        page_height_pt=500.0,
        crop_origin_px=(100.0, 100.0),
    )
    assert ocr_res["status"] == "success"
    assert ocr_res["extraction_method"] == "chandra_ocr"
    assert "Total Revenue" in ocr_res["text"]
    assert "123.45" in ocr_res["text"]
    assert ocr_res["blocks"][0]["bbox_pt_tl"] == [55.0, 60.0, 100.0, 70.0]
    assert ocr_res["blocks"][0]["recognition_confidence"] is None

    mock_client.convert_image.return_value = {
        "status": "complete",
        "success": True,
        "json": {
            "children": [
                {
                    "block_type": "Table",
                    "html": "<table><tr><th>Item</th><th>Value</th></tr><tr><td>Tax</td><td>50</td></tr></table>",
                    "bbox": [0, 0, 50, 20],
                }
            ]
        },
    }
    tbl_ext = TableExtractor(client=mock_client)
    tbl_res = tbl_ext.extract_scanned_table(
        crop_image_path=img_path,
        table_id="tbl_1",
        document_id="doc1",
        filename="scan.pdf",
        physical_page_number=1,
        bbox_pt_tl=[10.0, 20.0, 200.0, 200.0],
    )
    assert tbl_res["status"] == "success"
    assert tbl_res["extraction_method"] == "chandra_table"
    assert tbl_res["headers"] == ["Item", "Value"]
    assert tbl_res["rows"] == [["Tax", "50"]]
    assert parse_html_table("<table><tr><td>A</td></tr></table>") == [["A"]]


# 7 & 8. Chart extraction & fallback handling (unit test with mocked ChandraClient)
def test_chart_extraction_and_fallback(tmp_path: Path) -> None:
    crop_path = tmp_path / "chart.png"
    crop_path.write_bytes(b"fake_chart")

    mock_ocr = MagicMock()
    mock_ocr.extract_from_image.return_value = {"text": "2023 10% 2024 12%", "status": "success", "blocks": []}

    mock_client = MagicMock()
    mock_client.config = ChandraConfig(
        ocr_provider="chandra",
        api_key="test_key",
        api_url="https://www.datalab.to/api/v1/convert",
        ocr_mode="balanced",
        table_mode="accurate",
        chart_mode="accurate",
        max_concurrent_requests=2,
    )
    mock_client.convert_image.return_value = {
        "status": "complete",
        "success": True,
        "json": {
            "children": [
                {
                    "block_type": "Figure",
                    "caption": "Growth Chart",
                    "chart_data": {
                        "chart_type": "bar",
                        "extracted_values": [{"label": "2023", "value": 10.0}],
                    },
                }
            ]
        },
    }

    chart_ext = ChartExtractor(ocr_extractor=mock_ocr, client=mock_client)
    res_ok = chart_ext.extract_chart(
        crop_image_path=crop_path,
        chart_id="ch_1",
        document_id="doc1",
        filename="rep.pdf",
        physical_page_number=2,
        bbox_pt_tl=[50.0, 50.0, 300.0, 250.0],
        img_width=1000,
        img_height=1000,
        page_width_pt=500.0,
        page_height_pt=500.0,
        crop_origin_px=(0.0, 0.0),
    )
    assert res_ok["status"] == "success"
    assert res_ok["extraction_method"] == "chandra_chart"
    assert res_ok["chart_type"] == "bar"

    # Simulate API failure -> preserve unresolved state with OCR text
    mock_client.convert_image.side_effect = ChandraAPIError("quota exhausted", status_code=402)
    res_fb = chart_ext.extract_chart(
        crop_image_path=crop_path,
        chart_id="ch_2",
        document_id="doc1",
        filename="rep.pdf",
        physical_page_number=2,
        bbox_pt_tl=[50.0, 50.0, 300.0, 250.0],
        img_width=1000,
        img_height=1000,
        page_width_pt=500.0,
        page_height_pt=500.0,
        crop_origin_px=(0.0, 0.0),
    )
    assert res_fb["status"] == "unresolved"
    assert res_fb["extraction_method"] == "chandra_chart"
    assert "2023 10%" in res_fb["ocr_text"]


# 9-15. End-to-end pipeline test (Phase 1 loading, duplicate prevention, integrity, error handling)
def test_pipeline_end_to_end_and_duplicate_prevention(tmp_path: Path) -> None:
    ds_dir = tmp_path / "Data"
    ds_dir.mkdir()
    insp_dir = tmp_path / "inspection"
    out_dir = tmp_path / "extracted"

    pdf_path = ds_dir / "report.pdf"
    _build_pdf_with_text_and_table(pdf_path)
    orig_hash = hashlib.sha256(pdf_path.read_bytes()).hexdigest()

    inspect_dataset(ds_dir, insp_dir)
    verif = verify_phase1_artifacts(ds_dir, insp_dir)
    assert verif["counts_consistent"] is True
    assert verif["hash_mismatches"] == []

    pipe = ExtractionPipeline(ds_dir, insp_dir, out_dir)
    # Mock layout detector to return 1 text region + 1 table region
    pipe.layout_detector = MagicMock()
    pipe.layout_detector.detect_regions.return_value = [
        DetectedRegion(
            region_id="doc_test_p0001_r001",
            document_id=verif["docs"][0]["document_id"],
            filename="report.pdf",
            physical_page_number=1,
            raw_label="text",
            content_type="text_block",
            bbox_px=[0.0, 0.0, 612.0, 150.0],
            bbox_pt_tl=[0.0, 0.0, 612.0, 150.0],
            bbox_norm=[0.0, 0.0, 1.0, 0.189],
            coordinate_system="pdf_pt_tl",
            page_dimensions={"width": 612.0, "height": 792.0},
            reading_order=1,
            detection_method="mock",
            confidence=0.99,
        ),
        DetectedRegion(
            region_id="doc_test_p0001_r002",
            document_id=verif["docs"][0]["document_id"],
            filename="report.pdf",
            physical_page_number=1,
            raw_label="table",
            content_type="table",
            bbox_px=[50.0, 170.0, 400.0, 270.0],
            bbox_pt_tl=[50.0, 170.0, 400.0, 270.0],
            bbox_norm=[0.08, 0.21, 0.65, 0.34],
            coordinate_system="pdf_pt_tl",
            page_dimensions={"width": 612.0, "height": 792.0},
            reading_order=2,
            detection_method="mock",
            confidence=0.95,
        ),
    ]

    summary1 = pipe.run()
    assert summary1["total_pages_processed"] == 1
    assert summary1["saved_evidence_records"] == 2
    assert summary1["tables_detected"] == 1
    assert summary1["successfully_parsed_tables"] == 1

    ev_lines_1 = (out_dir / "metadata" / "evidence_records.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(ev_lines_1) == 2

    # Repeated execution must not append duplicates
    summary2 = pipe.run()
    ev_lines_2 = (out_dir / "metadata" / "evidence_records.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(ev_lines_2) == 2
    assert summary2["saved_evidence_records"] == 2

    # Original PDF unchanged
    assert hashlib.sha256(pdf_path.read_bytes()).hexdigest() == orig_hash


def test_page_ocr_matching_and_checkpoint_resume(tmp_path: Path) -> None:
    # 1. Test page-level OCR block matching prevents duplicates and preserves reading order
    blocks = [
        {"ocr_block_id": "b2", "extracted_text": "Second line", "bbox_pt_tl": [20, 80, 120, 95], "recognition_confidence": 0.9},
        {"ocr_block_id": "b1", "extracted_text": "First line", "bbox_pt_tl": [20, 50, 120, 65], "recognition_confidence": 0.95},
        {"ocr_block_id": "b3", "extracted_text": "Other region", "bbox_pt_tl": [20, 300, 120, 320], "recognition_confidence": 0.85},
    ]
    used: set[str] = set()
    m1 = match_ocr_blocks_to_bbox(blocks, [10, 40, 200, 110], used)
    assert m1["status"] == "success"
    assert m1["text"] == "First line\nSecond line"
    assert used == {"b1", "b2"}
    # Re-matching same region returns empty because blocks are already claimed
    m1_again = match_ocr_blocks_to_bbox(blocks, [10, 40, 200, 110], used)
    assert m1_again["status"] == "empty"

    # 2. Test checkpoint & resume + Pass A / Pass B chart flow
    ds_dir = tmp_path / "Data"
    ds_dir.mkdir()
    insp_dir = tmp_path / "inspection"
    out_dir = tmp_path / "extracted"
    pdf_path = ds_dir / "report.pdf"
    _build_pdf_with_text_and_table(pdf_path)
    inspect_dataset(ds_dir, insp_dir)
    real_doc_id = json.loads((insp_dir / "document_inventory.json").read_text(encoding="utf-8"))[0]["document_id"]

    pipe = ExtractionPipeline(ds_dir, insp_dir, out_dir)
    pipe.layout_detector = MagicMock()
    pipe.layout_detector.detect_regions.return_value = [
        DetectedRegion(
            region_id=f"{real_doc_id}_p0001_r001",
            document_id=real_doc_id,
            filename="report.pdf",
            physical_page_number=1,
            raw_label="chart",
            content_type="chart",
            bbox_px=[50.0, 50.0, 300.0, 250.0],
            bbox_pt_tl=[50.0, 50.0, 300.0, 250.0],
            bbox_norm=[0.08, 0.06, 0.49, 0.31],
            coordinate_system="pdf_pt_tl",
            page_dimensions={"width": 612.0, "height": 792.0},
            reading_order=1,
            detection_method="mock",
            confidence=0.95,
        )
    ]
    pipe.ocr_extractor = MagicMock()
    pipe.ocr_extractor.extract_from_image.return_value = {"text": "2024 50%", "status": "success"}
    pipe.chart_extractor = ChartExtractor(ocr_extractor=pipe.ocr_extractor)

    # Pass A only
    s_a = pipe.run(pass_mode="pass_a")
    assert s_a["total_pages_processed"] == 1
    assert s_a["resumed_pages_reused"] == 0
    assert s_a["charts_detected"] == 1
    assert s_a["successfully_parsed_charts"] == 0

    # Resume Pass A -> should reuse checkpoint without calling layout_detector again
    pipe.layout_detector.detect_regions.reset_mock()
    s_a2 = pipe.run(pass_mode="pass_a", resume=True)
    assert s_a2["resumed_pages_reused"] == 1
    pipe.layout_detector.detect_regions.assert_not_called()

    # Pass B -> resolve pending chart via mocked ChandraClient
    mock_client = MagicMock()
    mock_client.config = pipe.chandra_config
    mock_client.convert_image.return_value = {
        "status": "complete",
        "success": True,
        "json": {
            "children": [
                {
                    "block_type": "Figure",
                    "chart_data": {"chart_type": "bar", "extracted_values": [{"label": "2024", "value": 50}]},
                }
            ]
        },
    }
    pipe.chart_extractor._client = mock_client
    s_b = pipe.run(pass_mode="pass_b", resume=True)
    assert s_b["pass_b_charts_processed"] == 1
    assert s_b["successfully_parsed_charts"] == 1
    assert s_b["saved_evidence_records"] == 1

    # Config change (render_dpi) invalidates checkpoint on resume
    pipe_new_dpi = ExtractionPipeline(ds_dir, insp_dir, out_dir, render_dpi=200)
    pipe_new_dpi.layout_detector = MagicMock()
    pipe_new_dpi.layout_detector.detect_regions.return_value = []
    pipe_new_dpi.ocr_extractor = MagicMock()
    pipe_new_dpi.ocr_extractor.extract_from_image.return_value = {"text": "x", "status": "success", "blocks": [], "avg_confidence": None}
    s_new = pipe_new_dpi.run(pass_mode="pass_a", resume=True)
    assert s_new["resumed_pages_reused"] == 0


def test_chandra_client_async_lifecycle_retries_and_cache(tmp_path: Path) -> None:
    img = tmp_path / "sample.png"
    img.write_bytes(b"png_bytes")

    cfg = ChandraConfig(
        ocr_provider="chandra",
        api_key="secret_test_key",
        api_url="https://www.datalab.to/api/v1/convert",
        ocr_mode="balanced",
        table_mode="accurate",
        chart_mode="accurate",
        max_concurrent_requests=2,
        poll_interval_seconds=0.01,
        max_retries=2,
    )
    mock_session = MagicMock()

    # 1. Rate-limit (429) -> retry -> 200 submit -> poll processing -> poll complete
    r429 = MagicMock(status_code=429, headers={"Retry-After": "0.01"}, text="rate limit")
    r200_sub = MagicMock(status_code=200)
    r200_sub.json.return_value = {
        "success": True,
        "request_id": "req_123",
        "request_check_url": "https://www.datalab.to/api/v1/convert/req_123",
    }
    r_poll_1 = MagicMock(status_code=200)
    r_poll_1.json.return_value = {"status": "processing"}
    r_poll_2 = MagicMock(status_code=200)
    r_poll_2.json.return_value = {"status": "complete", "success": True, "json": {"children": []}}

    mock_session.post.side_effect = [r429, r200_sub]
    mock_session.get.side_effect = [r_poll_1, r_poll_2]

    client = ChandraClient(config=cfg, cache_dir=tmp_path / "cache", session=mock_session)
    res1 = client.convert_image(img, mode="balanced")
    assert res1["status"] == "complete"
    assert client.stats["retried_requests"] == 1
    assert client.stats["submitted_requests"] == 2
    assert client.stats["polled_requests"] == 2

    # Second call on identical image & mode hits disk cache (no HTTP call)
    res2 = client.convert_image(img, mode="balanced")
    assert res2 == res1
    assert client.stats["cache_hits"] == 1
    assert mock_session.post.call_count == 2

    # 2. Permanent 401 auth failure is NOT retried
    img2 = tmp_path / "sample2.png"
    img2.write_bytes(b"other_png")
    r401 = MagicMock(status_code=401, text="Unauthorized")
    mock_session.post.side_effect = [r401]
    with pytest.raises(ChandraAPIError) as exc_info:
        client.convert_image(img2, mode="balanced")
    assert exc_info.value.status_code == 401
    assert exc_info.value.retryable is False


