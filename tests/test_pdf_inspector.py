"""Unit and integration tests for Phase 1 PDF inspector."""

from __future__ import annotations

import json
from pathlib import Path

import pypdfium2 as pdfium
import pytest

from src.inspection.pdf_inspector import (
    PDFInspector,
    compute_sha256,
    inspect_dataset,
)


def _build_minimal_pdf(pages_spec: list[dict]) -> bytes:
    """Build a valid minimal PDF in memory for controlled test fixtures.

    Each item in pages_spec can have:
      - "text": str (optional native text to draw)
      - "image": bool (optional 1x1 RGB image XObject)
    """
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # Reserve 1: Catalog, 2: Pages, 3: Font
    catalog_id = add_obj(b"")
    pages_id = add_obj(b"")
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids: list[int] = []
    for spec in pages_spec:
        stream_parts: list[bytes] = []
        resources_parts: list[bytes] = []

        if spec.get("text"):
            text_escaped = (
                spec["text"]
                .replace("\\", "\\\\")
                .replace("(", "\\(")
                .replace(")", "\\)")
            )
            stream_parts.append(
                f"BT /F1 12 Tf 72 720 Td ({text_escaped}) Tj ET".encode("latin-1")
            )
            resources_parts.append(f"/Font << /F1 {font_id} 0 R >>".encode("latin-1"))

        if spec.get("image"):
            # 1x1 RGB pixel image XObject
            img_stream = b"\xff\x00\x00"
            img_id = add_obj(
                (
                    f"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 "
                    f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Length {len(img_stream)} >>\n"
                ).encode("latin-1")
                + b"stream\n"
                + img_stream
                + b"\nendstream"
            )
            stream_parts.append(b"q 200 0 0 200 100 400 cm /Im1 Do Q")
            resources_parts.append(f"/XObject << /Im1 {img_id} 0 R >>".encode("latin-1"))

        content_bytes = b"\n".join(stream_parts)
        content_id = add_obj(
            f"<< /Length {len(content_bytes)} >>\nstream\n".encode("latin-1")
            + content_bytes
            + b"\nendstream"
        )
        res_str = b" ".join(resources_parts)
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << ".encode("latin-1")
            + res_str
            + f" >> /Contents {content_id} 0 R >>".encode("latin-1")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("latin-1")
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def test_pdf_discovery_and_missing_empty_dirs(tmp_path: Path) -> None:
    inspector = PDFInspector()

    missing_dir = tmp_path / "does_not_exist"
    with pytest.raises(FileNotFoundError):
        inspector.discover_pdfs(missing_dir)

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    assert inspector.discover_pdfs(empty_dir) == []

    # Create mixed files
    (empty_dir / "b.pdf").write_bytes(b"%PDF-1.4")
    (empty_dir / "A.PDF").write_bytes(b"%PDF-1.4")
    (empty_dir / "notes.txt").write_text("ignore me", encoding="utf-8")

    found = inspector.discover_pdfs(empty_dir)
    assert [p.name for p in found] == ["A.PDF", "b.pdf"]


def test_missing_and_empty_dataset_summary(tmp_path: Path) -> None:
    out_missing = tmp_path / "out_missing"
    summary_missing = inspect_dataset(tmp_path / "missing", out_missing)
    assert summary_missing["total_pdfs_discovered"] == 0
    assert len(summary_missing["errors"]) == 1
    assert (out_missing / "inspection_summary.json").exists()

    empty_dir = tmp_path / "empty_ds"
    empty_dir.mkdir()
    out_empty = tmp_path / "out_empty"
    summary_empty = inspect_dataset(empty_dir, out_empty)
    assert summary_empty["total_pdfs_discovered"] == 0
    assert any("Empty dataset directory" in e for e in summary_empty["errors"])


def test_document_and_page_classification(tmp_path: Path) -> None:
    ds_dir = tmp_path / "pdfs"
    ds_dir.mkdir()

    # 1. Normal PDF with native text + table caption
    normal_pdf = ds_dir / "normal_report.pdf"
    normal_pdf.write_bytes(
        _build_minimal_pdf([
            {"text": "Table 1.1 Revenue Summary for Fiscal Year 2025 with detailed figures across sectors."},
            {"text": "This page contains regular narrative paragraph text explaining macroeconomic trends."},
        ])
    )

    # 2. Scanned PDF (image only, no native text)
    scanned_pdf = ds_dir / "scanned_doc.pdf"
    scanned_pdf.write_bytes(
        _build_minimal_pdf([
            {"image": True},
        ])
    )

    # 3. Mixed PDF (one native text page, one image-only page, one blank page)
    mixed_pdf = ds_dir / "mixed_doc.pdf"
    mixed_pdf.write_bytes(
        _build_minimal_pdf([
            {"text": "Introduction chapter with machine readable text."},
            {"image": True},
            {},
        ])
    )

    # 4. Corrupted PDF
    corrupt_pdf = ds_dir / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"not a valid pdf file")

    # Record original hashes before inspection
    orig_hashes = {p.name: compute_sha256(p) for p in ds_dir.iterdir()}

    out_dir = tmp_path / "inspection"
    summary = inspect_dataset(ds_dir, out_dir)

    assert summary["total_pdfs_discovered"] == 4
    assert summary["successfully_inspected_pdfs"] == 3
    assert summary["failed_pdfs"] == 1
    assert summary["total_pages_inspected"] == 6
    assert summary["normal_pdf_count"] == 1
    assert summary["scanned_pdf_count"] == 1
    assert summary["mixed_pdf_count"] == 1
    assert summary["unknown_pdf_count"] == 1

    # Verify JSON and JSONL outputs
    doc_inv = json.loads((out_dir / "document_inventory.json").read_text(encoding="utf-8"))
    assert len(doc_inv) == 4
    by_name = {d["filename"]: d for d in doc_inv}
    assert by_name["normal_report.pdf"]["preliminary_document_type"] == "Normal PDF"
    assert by_name["normal_report.pdf"]["page_count"] == 2
    assert by_name["scanned_doc.pdf"]["preliminary_document_type"] == "Scanned PDF"
    assert by_name["mixed_doc.pdf"]["preliminary_document_type"] == "Mixed PDF"
    assert by_name["corrupt.pdf"]["can_open"] is False
    assert by_name["corrupt.pdf"]["inspection_status"] == "failed"
    assert len(by_name["corrupt.pdf"]["errors"]) >= 1

    page_lines = (out_dir / "page_inventory.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(page_lines) == 6
    pages = [json.loads(line) for line in page_lines]

    # Consistency between document page_count sum and page_inventory count
    valid_page_sum = sum(d["page_count"] or 0 for d in doc_inv if d["can_open"])
    assert valid_page_sum == len(pages) == summary["total_pages_inspected"]

    # Check page-level classifications
    mixed_pages = [p for p in pages if p["filename"] == "mixed_doc.pdf"]
    assert [p["preliminary_page_type"] for p in mixed_pages] == [
        "Native text",
        "Likely scanned",
        "Blank",
    ]
    assert mixed_pages[0]["native_text_available"] is True
    assert mixed_pages[1]["image_object_present"] is True
    assert mixed_pages[1]["native_text_available"] is False

    # Verify duplicate-free output after repeated execution
    inspect_dataset(ds_dir, out_dir)
    doc_inv_2 = json.loads((out_dir / "document_inventory.json").read_text(encoding="utf-8"))
    page_lines_2 = (out_dir / "page_inventory.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(doc_inv_2) == 4
    assert len(page_lines_2) == 6

    # Verify original PDFs remain unchanged
    after_hashes = {p.name: compute_sha256(p) for p in ds_dir.iterdir()}
    assert after_hashes == orig_hashes
