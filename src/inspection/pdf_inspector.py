"""Phase 1 PDF dataset inspector using pypdfium2.

Performs read-only document-level and page-level inspection of PDFs,
recording observable structural signals and preliminary classifications
without performing OCR, full-text extraction, or Phase 2 layout parsing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

TABLE_CAPTION_RE = re.compile(
    r"(?im)^\s*(?:table|annexure|statement|appendix)\s*(?:no\.?\s*)?[\dIVXLC]+(?:\.[\d]+)*\b"
    r"|\btable\s+\d+(?:\.\d+)*\b",
)
CHART_CAPTION_RE = re.compile(
    r"(?im)^\s*(?:chart|figure|fig\.?|graph|diagram)\s*(?:no\.?\s*)?[\dIVXLC]+(?:\.[\d]+)*\b"
    r"|\b(?:chart|figure|fig\.?|graph)\s+\d+(?:\.\d+)*\b",
)

DOC_TYPES = ("Normal PDF", "Scanned PDF", "Mixed PDF", "Unknown")
PAGE_TYPES = ("Native text", "Likely scanned", "Mixed content", "Blank", "Unknown")


@dataclass
class PageInspectionRecord:
    """Inspection record for a single physical PDF page."""

    document_id: str
    filename: str
    physical_page_number: int
    page_dimensions: dict[str, float]
    rotation: int
    native_text_char_count: int
    native_text_available: bool
    image_object_present: bool
    vector_graphic_present: bool
    preliminary_page_type: str
    observable_content_indicators: dict[str, Any]
    classification_evidence: list[str]
    requires_further_analysis: bool
    errors: list[str] = field(default_factory=list)


@dataclass
class DocumentInspectionRecord:
    """Inspection record for a single PDF document."""

    document_id: str
    filename: str
    file_size: int
    file_hash: str
    page_count: int | None
    can_open: bool
    is_encrypted: bool
    preliminary_document_type: str
    inspection_status: str
    errors: list[str] = field(default_factory=list)


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file without modifying it."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _detect_page_objects(page: pdfium.PdfPage) -> tuple[bool, bool, bool, list[str]]:
    """Inspect page objects for images, vector graphics, and unsupported types."""
    image_present = False
    vector_present = False
    text_obj_present = False
    notes: list[str] = []

    try:
        for obj in page.get_objects():
            obj_type = getattr(obj, "type", None)
            if obj_type == pdfium_c.FPDF_PAGEOBJ_IMAGE:
                image_present = True
            elif obj_type in (pdfium_c.FPDF_PAGEOBJ_PATH, pdfium_c.FPDF_PAGEOBJ_SHADING):
                vector_present = True
            elif obj_type == pdfium_c.FPDF_PAGEOBJ_TEXT:
                text_obj_present = True
            elif obj_type == pdfium_c.FPDF_PAGEOBJ_FORM:
                # Form XObjects are traversed by get_objects(max_depth=15),
                # but record presence if encountered directly.
                continue
            else:
                notes.append(f"unsupported_page_object_type:{obj_type}")
    except Exception as exc:  # pragma: no cover - defensive guard for PDFium object errors
        notes.append(f"page_object_inspection_error:{exc}")

    return image_present, vector_present, text_obj_present, notes


def _analyze_observable_indicators(
    text: str,
    image_present: bool,
    vector_present: bool,
    text_obj_present: bool,
) -> dict[str, Any]:
    """Collect preliminary observable content indicators without OCR or extraction."""
    stripped = text.strip()
    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
    signals: list[str] = []

    text_paragraphs_likely = len(stripped) >= 80 and len(stripped.split()) >= 12
    if text_paragraphs_likely:
        signals.append("native_text_paragraphs_likely")
    elif stripped:
        signals.append("short_native_text_present")

    if text_obj_present:
        signals.append("text_objects_present")
    if image_present:
        signals.append("embedded_image_objects_present")
    if vector_present:
        signals.append("vector_graphic_objects_present")

    table_caption_match = bool(TABLE_CAPTION_RE.search(stripped)) if stripped else False
    # Multi-column / tabular whitespace alignment heuristic (preliminary signal only)
    tabular_line_count = sum(1 for ln in lines if re.search(r"\S+\s{3,}\S+", ln))
    tabular_layout_signal = tabular_line_count >= 3

    table_candidate = table_caption_match or tabular_layout_signal
    if table_caption_match:
        signals.append("table_caption_keyword")
    if tabular_layout_signal:
        signals.append("tabular_whitespace_alignment")

    chart_caption_match = bool(CHART_CAPTION_RE.search(stripped)) if stripped else False
    chart_candidate = chart_caption_match or (vector_present and bool(stripped) and image_present)
    if chart_caption_match:
        signals.append("chart_caption_keyword")
    if vector_present and bool(stripped):
        signals.append("vector_graphics_with_text")

    return {
        "text_paragraphs_likely": text_paragraphs_likely,
        "table_candidate": table_candidate,
        "chart_candidate": chart_candidate,
        "embedded_images_present": image_present,
        "vector_graphics_present": vector_present,
        "signals": signals,
    }


def _classify_page(
    native_text_char_count: int,
    stripped_text_len: int,
    image_present: bool,
    vector_present: bool,
    indicators: dict[str, Any],
    obj_notes: list[str],
) -> tuple[str, list[str], bool]:
    """Determine preliminary page classification, evidence, and review flag."""
    evidence: list[str] = []
    native_available = stripped_text_len > 0

    if not native_available and not image_present and not vector_present:
        evidence.append("no_native_text_no_images_no_vectors")
        return "Blank", evidence, False

    if not native_available and (image_present or vector_present):
        if image_present:
            evidence.append("no_usable_native_text_with_image_objects")
        if vector_present:
            evidence.append("no_usable_native_text_with_vector_graphics")
        return "Likely scanned", evidence, True

    # Native text is available
    evidence.append(f"native_text_chars:{native_text_char_count}")
    has_visual_or_structured = (
        image_present
        or vector_present
        or indicators["table_candidate"]
        or indicators["chart_candidate"]
    )
    if has_visual_or_structured:
        if image_present:
            evidence.append("embedded_images_detected")
        if vector_present:
            evidence.append("vector_graphics_detected")
        if indicators["table_candidate"]:
            evidence.append("table_candidate_signals")
        if indicators["chart_candidate"]:
            evidence.append("chart_candidate_signals")
        return "Mixed content", evidence, True

    if stripped_text_len < 30:
        evidence.append("low_native_text_char_count_needs_review")
        return "Native text", evidence, True

    if any(note.startswith("unsupported_page_object_type") for note in obj_notes):
        evidence.append("unsupported_page_objects_present")
        return "Native text", evidence, True

    evidence.append("native_text_only")
    return "Native text", evidence, False


def classify_document(page_records: list[PageInspectionRecord], can_open: bool) -> str:
    """Classify a document using combined page inspection results."""
    if not can_open or not page_records:
        return "Unknown"

    valid_pages = [p for p in page_records if p.preliminary_page_type != "Unknown"]
    if not valid_pages:
        return "Unknown"

    content_pages = [p for p in valid_pages if p.preliminary_page_type != "Blank"]
    if not content_pages:
        return "Unknown"

    scanned_count = sum(1 for p in content_pages if p.preliminary_page_type == "Likely scanned")
    native_or_mixed = sum(
        1 for p in content_pages if p.preliminary_page_type in ("Native text", "Mixed content")
    )

    if scanned_count == len(content_pages):
        return "Scanned PDF"
    if scanned_count == 0 and native_or_mixed == len(content_pages):
        return "Normal PDF"
    if scanned_count > 0 and native_or_mixed > 0:
        return "Mixed PDF"
    return "Unknown"


class PDFInspector:
    """Read-only PDF dataset inspector for Phase 1."""

    def discover_pdfs(self, dataset_dir: Path) -> list[Path]:
        """Discover PDF files in dataset_dir sorted deterministically by filename."""
        if not dataset_dir.exists():
            raise FileNotFoundError(f"Dataset directory does not exist: {dataset_dir}")
        if not dataset_dir.is_dir():
            raise NotADirectoryError(f"Dataset path is not a directory: {dataset_dir}")

        pdfs = [
            p
            for p in dataset_dir.iterdir()
            if p.is_file() and p.suffix.lower() == ".pdf"
        ]
        return sorted(pdfs, key=lambda p: p.name.lower())

    def inspect_document(
        self, pdf_path: Path
    ) -> tuple[DocumentInspectionRecord, list[PageInspectionRecord]]:
        """Inspect a single PDF document and all of its pages."""
        filename = pdf_path.name
        errors: list[str] = []

        try:
            file_size = pdf_path.stat().st_size
            file_hash = compute_sha256(pdf_path)
            document_id = f"doc_{file_hash[:12]}"
        except OSError as exc:
            doc_record = DocumentInspectionRecord(
                document_id=f"doc_err_{filename}",
                filename=filename,
                file_size=0,
                file_hash="",
                page_count=None,
                can_open=False,
                is_encrypted=False,
                preliminary_document_type="Unknown",
                inspection_status="failed",
                errors=[f"file_read_error: {exc}"],
            )
            return doc_record, []

        if file_size == 0:
            doc_record = DocumentInspectionRecord(
                document_id=document_id,
                filename=filename,
                file_size=file_size,
                file_hash=file_hash,
                page_count=0,
                can_open=False,
                is_encrypted=False,
                preliminary_document_type="Unknown",
                inspection_status="failed",
                errors=["empty_pdf_file"],
            )
            return doc_record, []

        doc: pdfium.PdfDocument | None = None
        page_records: list[PageInspectionRecord] = []
        is_encrypted = False

        try:
            doc = pdfium.PdfDocument(str(pdf_path))
            page_count = len(doc)
        except pdfium.PdfiumError as exc:
            msg = str(exc)
            if "password" in msg.lower() or "encrypt" in msg.lower():
                is_encrypted = True
            doc_record = DocumentInspectionRecord(
                document_id=document_id,
                filename=filename,
                file_size=file_size,
                file_hash=file_hash,
                page_count=None,
                can_open=False,
                is_encrypted=is_encrypted,
                preliminary_document_type="Unknown",
                inspection_status="failed",
                errors=[f"pdf_open_error: {msg}"],
            )
            return doc_record, []
        except Exception as exc:
            doc_record = DocumentInspectionRecord(
                document_id=document_id,
                filename=filename,
                file_size=file_size,
                file_hash=file_hash,
                page_count=None,
                can_open=False,
                is_encrypted=False,
                preliminary_document_type="Unknown",
                inspection_status="failed",
                errors=[f"unexpected_open_error: {exc}"],
            )
            return doc_record, []

        try:
            for idx in range(page_count):
                page_num = idx + 1
                page_rec = self._inspect_page(doc, idx, page_num, document_id, filename)
                page_records.append(page_rec)
                if page_rec.errors:
                    errors.extend(
                        f"page_{page_num}: {err}" for err in page_rec.errors
                    )
        finally:
            if doc is not None:
                doc.close()

        prelim_doc_type = classify_document(page_records, can_open=True)
        status = "success" if not errors else "partial"
        doc_record = DocumentInspectionRecord(
            document_id=document_id,
            filename=filename,
            file_size=file_size,
            file_hash=file_hash,
            page_count=page_count,
            can_open=True,
            is_encrypted=is_encrypted,
            preliminary_document_type=prelim_doc_type,
            inspection_status=status,
            errors=errors,
        )
        return doc_record, page_records

    def _inspect_page(
        self,
        doc: pdfium.PdfDocument,
        page_index: int,
        physical_page_number: int,
        document_id: str,
        filename: str,
    ) -> PageInspectionRecord:
        """Inspect a single page within an open PdfDocument."""
        page: pdfium.PdfPage | None = None
        textpage: pdfium.PdfTextPage | None = None
        try:
            page = doc[page_index]
            width, height = page.get_size()
            rotation = int(page.get_rotation())
            textpage = page.get_textpage()
            char_count = int(textpage.count_chars())
            text = textpage.get_text_bounded() or ""
            stripped_len = len(text.strip())

            image_present, vector_present, text_obj_present, obj_notes = _detect_page_objects(page)
            indicators = _analyze_observable_indicators(
                text=text,
                image_present=image_present,
                vector_present=vector_present,
                text_obj_present=text_obj_present,
            )
            if obj_notes:
                indicators["signals"].extend(obj_notes)

            page_type, evidence, requires_review = _classify_page(
                native_text_char_count=char_count,
                stripped_text_len=stripped_len,
                image_present=image_present,
                vector_present=vector_present,
                indicators=indicators,
                obj_notes=obj_notes,
            )

            return PageInspectionRecord(
                document_id=document_id,
                filename=filename,
                physical_page_number=physical_page_number,
                page_dimensions={"width": round(float(width), 2), "height": round(float(height), 2)},
                rotation=rotation,
                native_text_char_count=char_count,
                native_text_available=stripped_len > 0,
                image_object_present=image_present,
                vector_graphic_present=vector_present,
                preliminary_page_type=page_type,
                observable_content_indicators=indicators,
                classification_evidence=evidence,
                requires_further_analysis=requires_review,
                errors=[],
            )
        except Exception as exc:
            return PageInspectionRecord(
                document_id=document_id,
                filename=filename,
                physical_page_number=physical_page_number,
                page_dimensions={"width": 0.0, "height": 0.0},
                rotation=0,
                native_text_char_count=0,
                native_text_available=False,
                image_object_present=False,
                vector_graphic_present=False,
                preliminary_page_type="Unknown",
                observable_content_indicators={
                    "text_paragraphs_likely": False,
                    "table_candidate": False,
                    "chart_candidate": False,
                    "embedded_images_present": False,
                    "vector_graphics_present": False,
                    "signals": [],
                },
                classification_evidence=["page_inspection_failed"],
                requires_further_analysis=True,
                errors=[str(exc)],
            )
        finally:
            if textpage is not None:
                textpage.close()
            if page is not None:
                page.close()


def inspect_dataset(dataset_dir: Path, output_dir: Path) -> dict[str, Any]:
    """Run Phase 1 inspection over dataset_dir and write outputs to output_dir."""
    start_time = time.perf_counter()
    inspector = PDFInspector()
    global_errors: list[str] = []

    doc_records: list[DocumentInspectionRecord] = []
    page_records: list[PageInspectionRecord] = []

    try:
        pdf_paths = inspector.discover_pdfs(dataset_dir)
    except (FileNotFoundError, NotADirectoryError) as exc:
        global_errors.append(str(exc))
        pdf_paths = []

    if not global_errors and not pdf_paths:
        global_errors.append(f"Empty dataset directory (no PDF files found): {dataset_dir}")

    for pdf_path in pdf_paths:
        doc_rec, pages = inspector.inspect_document(pdf_path)
        doc_records.append(doc_rec)
        page_records.extend(pages)
        if doc_rec.errors:
            global_errors.extend(f"{doc_rec.filename}: {err}" for err in doc_rec.errors)

    elapsed_seconds = round(time.perf_counter() - start_time, 4)

    doc_type_counts = Counter(d.preliminary_document_type for d in doc_records)
    page_type_counts = Counter(p.preliminary_page_type for p in page_records)

    summary: dict[str, Any] = {
        "dataset_directory": str(dataset_dir),
        "total_pdfs_discovered": len(pdf_paths),
        "successfully_inspected_pdfs": sum(1 for d in doc_records if d.can_open),
        "failed_pdfs": sum(1 for d in doc_records if not d.can_open),
        "total_pages_inspected": len(page_records),
        "normal_pdf_count": doc_type_counts.get("Normal PDF", 0),
        "scanned_pdf_count": doc_type_counts.get("Scanned PDF", 0),
        "mixed_pdf_count": doc_type_counts.get("Mixed PDF", 0),
        "unknown_pdf_count": doc_type_counts.get("Unknown", 0),
        "page_classification_counts": {
            page_type: page_type_counts.get(page_type, 0) for page_type in PAGE_TYPES
        },
        "pages_requiring_further_inspection": sum(
            1 for p in page_records if p.requires_further_analysis
        ),
        "table_candidate_pages_count": sum(
            1 for p in page_records if p.observable_content_indicators.get("table_candidate", False)
        ),
        "chart_candidate_pages_count": sum(
            1 for p in page_records if p.observable_content_indicators.get("chart_candidate", False)
        ),
        "inspection_execution_time_seconds": elapsed_seconds,
        "errors": global_errors,
    }

    _write_outputs(output_dir, doc_records, page_records, summary)
    return summary


def _write_outputs(
    output_dir: Path,
    doc_records: list[DocumentInspectionRecord],
    page_records: list[PageInspectionRecord],
    summary: dict[str, Any],
) -> None:
    """Write inspection JSON/JSONL artifacts cleanly (overwrite mode, no duplicates)."""
    output_dir.mkdir(parents=True, exist_ok=True)

    doc_inv_path = output_dir / "document_inventory.json"
    page_inv_path = output_dir / "page_inventory.jsonl"
    summary_path = output_dir / "inspection_summary.json"

    with doc_inv_path.open("w", encoding="utf-8") as fh:
        json.dump([asdict(d) for d in doc_records], fh, indent=2)

    with page_inv_path.open("w", encoding="utf-8") as fh:
        for p in page_records:
            fh.write(json.dumps(asdict(p)) + "\n")

    with summary_path.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)


def main() -> None:
    """CLI entry point for Phase 1 dataset inspection."""
    parser = argparse.ArgumentParser(description="Phase 1 PDF Dataset Inspector")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("Data"),
        help="Directory containing PDF files to inspect (default: Data)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/inspection"),
        help="Directory to write inspection JSON/JSONL outputs (default: data/inspection)",
    )
    args = parser.parse_args()
    summary = inspect_dataset(args.input_dir, args.output_dir)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
