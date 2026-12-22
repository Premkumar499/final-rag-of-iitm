"""Chart region extraction:
Level 1: Native PDF vector + text
Level 2: Chandra OCR + OpenCV
Level 3: Chandra API chart_understanding (replaces PP-Chart2Table)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from src.extraction.chandra_client import ChandraClient, _iter_json_blocks, strip_html
from src.extraction.fast_chart_extractor import (
    extract_chart_level1_native,
    extract_chart_level2_ocr_cv,
)
from src.extraction.ocr_extractor import OCRExtractor


def _normalize_chandra_chart_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract structured chart_data, captions, and text from Chandra JSON payload."""
    blocks = _iter_json_blocks(payload.get("json") or {})
    chart_type: str | None = None
    caption: str | None = None
    extracted_values: list[Any] = []
    text_parts: list[str] = []
    raw_chart_blocks: list[dict[str, Any]] = []

    for blk in blocks:
        btype = str(blk.get("block_type") or blk.get("type") or "")
        if blk.get("caption") and not caption:
            caption = str(blk["caption"])
        if btype == "Caption" and not caption:
            caption = strip_html(str(blk.get("html") or blk.get("text") or ""))
        if isinstance(blk.get("chart_data"), dict):
            cd = blk["chart_data"]
            chart_type = cd.get("chart_type") or chart_type
            vals = cd.get("extracted_values") or cd.get("data") or []
            if isinstance(vals, list):
                extracted_values.extend(vals)
            raw_chart_blocks.append(blk)
        txt = str(blk.get("text") or "").strip() or strip_html(str(blk.get("html") or ""))
        if txt:
            text_parts.append(txt)

    return {
        "chart_type": chart_type,
        "caption": caption,
        "extracted_values": extracted_values,
        "raw_chart_text": "\n".join(text_parts),
        "raw_chart_output": raw_chart_blocks or blocks,
    }


class ChartExtractor:
    """3-level fast-first chart extractor with Chandra chart_understanding fallback."""

    def __init__(
        self,
        ocr_extractor: OCRExtractor | None = None,
        client: ChandraClient | None = None,
    ) -> None:
        self._client = client
        self._ocr_extractor = ocr_extractor or OCRExtractor(client=client)

    def _ensure_client(self) -> ChandraClient:
        if self._client is None:
            self._client = ChandraClient()
        return self._client

    def extract_chart(
        self,
        crop_image_path: Path,
        chart_id: str,
        document_id: str,
        filename: str,
        physical_page_number: int,
        bbox_pt_tl: Sequence[float] | None,
        img_width: int,
        img_height: int,
        page_width_pt: float,
        page_height_pt: float,
        crop_origin_px: tuple[float, float],
        native_text_in_region: str = "",
        use_vlm: bool = True,
        plumber_page: Any = None,
        pdfium_page: Any = None,
    ) -> dict[str, Any]:
        """Extract chart data via Level 1 (Native), Level 2 (OCR+CV), or Level 3 (Chandra)."""
        partial_l1: dict[str, Any] | None = None

        # Level 1: Native PDF chart extraction
        if plumber_page is not None and bbox_pt_tl is not None:
            l1 = extract_chart_level1_native(
                plumber_page=plumber_page,
                bbox_pt_tl=bbox_pt_tl,
                pdfium_page=pdfium_page,
                page_height_pt=page_height_pt,
            )
            if l1.get("status") == "success":
                return {
                    "chart_id": chart_id,
                    "document_id": document_id,
                    "filename": filename,
                    "pdf_page": physical_page_number,
                    "chart_title": l1.get("chart_title"),
                    "chart_type": l1.get("chart_type"),
                    "x_axis_labels": l1.get("x_axis_labels", []),
                    "y_axis_labels": l1.get("y_axis_labels", []),
                    "legend": l1.get("legend", []),
                    "series_names": l1.get("series_names", []),
                    "series_data": l1.get("series_data", []),
                    "printed_exact_values": l1.get("printed_exact_values", []),
                    "reference_periods": l1.get("x_axis_labels", []),
                    "data_values": l1.get("series_data", []) or l1.get("printed_exact_values", []),
                    "raw_chart_table_text": None,
                    "raw_chart_output": None,
                    "native_text_in_region": native_text_in_region,
                    "ocr_text": None,
                    "units": l1.get("units"),
                    "source_notes": None,
                    "crop_image_path": str(crop_image_path),
                    "bbox": list(bbox_pt_tl),
                    "coordinate_system": "pdf_pt_tl",
                    "extraction_method": "level1_native_vector",
                    "status": "success",
                    "verification_status": "unverified",
                    "error": None,
                }
            if l1.get("status") == "partial":
                partial_l1 = l1

        # Level 2: Lightweight Chandra OCR + OpenCV
        l2 = extract_chart_level2_ocr_cv(
            crop_image_path=crop_image_path,
            ocr_extractor=self._ocr_extractor,
            chart_id=chart_id,
            filename=filename,
            physical_page_number=physical_page_number,
            img_width=img_width,
            img_height=img_height,
            page_width_pt=page_width_pt,
            page_height_pt=page_height_pt,
            crop_origin_px=crop_origin_px,
        )
        if l2.get("status") == "success":
            return {
                "chart_id": chart_id,
                "document_id": document_id,
                "filename": filename,
                "pdf_page": physical_page_number,
                "chart_title": (partial_l1 or {}).get("chart_title") or l2.get("chart_title"),
                "chart_type": l2.get("chart_type"),
                "x_axis_labels": l2.get("x_axis_labels", []),
                "y_axis_labels": l2.get("y_axis_labels", []),
                "legend": l2.get("legend", []),
                "series_names": l2.get("series_names", []),
                "series_data": l2.get("series_data", []),
                "printed_exact_values": l2.get("printed_exact_values", []),
                "reference_periods": l2.get("x_axis_labels", []),
                "data_values": l2.get("printed_exact_values", []),
                "partial_level1_result": partial_l1,
                "raw_chart_table_text": None,
                "raw_chart_output": None,
                "native_text_in_region": native_text_in_region,
                "ocr_text": l2.get("ocr_text", ""),
                "units": (partial_l1 or {}).get("units"),
                "source_notes": None,
                "crop_image_path": str(crop_image_path),
                "bbox": list(bbox_pt_tl) if bbox_pt_tl else None,
                "coordinate_system": "pdf_pt_tl",
                "extraction_method": "level2_ocr_cv",
                "status": "success",
                "verification_status": "unverified",
                "error": None,
            }

        # Level 3: Defer to Pass B when use_vlm=False, or call Chandra chart_understanding
        if not use_vlm:
            return {
                "chart_id": chart_id,
                "document_id": document_id,
                "filename": filename,
                "pdf_page": physical_page_number,
                "chart_title": (partial_l1 or {}).get("chart_title"),
                "chart_type": (partial_l1 or {}).get("chart_type"),
                "x_axis_labels": (partial_l1 or {}).get("x_axis_labels", []),
                "y_axis_labels": (partial_l1 or {}).get("y_axis_labels", []),
                "legend": (partial_l1 or {}).get("legend", []),
                "series_names": (partial_l1 or {}).get("series_names", []),
                "reference_periods": [],
                "data_values": [],
                "partial_level1_result": partial_l1,
                "level2_reason": l2.get("reason"),
                "raw_chart_table_text": None,
                "raw_chart_output": None,
                "native_text_in_region": native_text_in_region,
                "ocr_text": l2.get("ocr_text", ""),
                "units": (partial_l1 or {}).get("units"),
                "source_notes": None,
                "crop_image_path": str(crop_image_path),
                "bbox": list(bbox_pt_tl) if bbox_pt_tl else None,
                "coordinate_system": "pdf_pt_tl",
                "extraction_method": "chandra_chart_fallback",
                "primary_attempt_error": None,
                "status": "pending_chart_vlm",
                "verification_status": "unresolved",
                "error": None,
            }

        return self.resolve_pending_chart({
            "chart_id": chart_id,
            "document_id": document_id,
            "filename": filename,
            "pdf_page": physical_page_number,
            "chart_title": (partial_l1 or {}).get("chart_title"),
            "chart_type": (partial_l1 or {}).get("chart_type"),
            "x_axis_labels": (partial_l1 or {}).get("x_axis_labels", []),
            "y_axis_labels": (partial_l1 or {}).get("y_axis_labels", []),
            "legend": (partial_l1 or {}).get("legend", []),
            "series_names": (partial_l1 or {}).get("series_names", []),
            "reference_periods": [],
            "data_values": [],
            "partial_level1_result": partial_l1,
            "native_text_in_region": native_text_in_region,
            "ocr_text": l2.get("ocr_text", ""),
            "units": (partial_l1 or {}).get("units"),
            "source_notes": None,
            "crop_image_path": str(crop_image_path),
            "bbox": list(bbox_pt_tl) if bbox_pt_tl else None,
            "coordinate_system": "pdf_pt_tl",
        })

    def resolve_pending_chart(self, chart_data: dict[str, Any]) -> dict[str, Any]:
        """Pass B: run Chandra API chart_understanding on a pending chart JSON."""
        crop_path = Path(chart_data["crop_image_path"])
        try:
            client = self._ensure_client()
            payload = client.convert_image(
                image_path=crop_path,
                mode=client.config.chart_mode,
                extras="chart_understanding",
                output_format="json",
            )
            norm = _normalize_chandra_chart_payload(payload)
            has_content = bool(norm["extracted_values"] or norm["raw_chart_text"])
            updated = dict(chart_data)
            updated.update({
                "chart_title": chart_data.get("chart_title") or norm["caption"],
                "chart_type": norm["chart_type"] or chart_data.get("chart_type"),
                "data_values": norm["extracted_values"],
                "raw_chart_table_text": norm["raw_chart_text"] or None,
                "raw_chart_output": norm["raw_chart_output"],
                "extraction_method": "chandra_chart",
                "status": "success" if has_content else "unresolved",
                "verification_status": "unverified" if has_content else "unresolved",
                "error": None if has_content else "chandra_chart_returned_empty",
            })
            return updated
        except Exception as exc:
            updated = dict(chart_data)
            updated.update({
                "extraction_method": "chandra_chart",
                "status": "unresolved",
                "verification_status": "unresolved",
                "primary_attempt_error": str(exc),
                "error": str(exc),
            })
            return updated
