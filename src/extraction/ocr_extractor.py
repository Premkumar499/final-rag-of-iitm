"""Scanned text OCR extractor using Datalab Chandra API."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.extraction.chandra_client import (
    ChandraClient,
    normalize_chandra_ocr_blocks,
)


@dataclass
class OCRBlock:
    """Single recognized OCR text block."""

    ocr_block_id: str
    extracted_text: str
    source_filename: str
    physical_page_number: int
    bbox_pt_tl: list[float] | None
    recognition_confidence: float | None
    extraction_method: str
    verification_status: str


class OCRExtractor:
    """OCR extractor backed by Datalab Chandra API (replaces local PaddleOCR)."""

    def __init__(self, client: ChandraClient | None = None, lang: str = "en") -> None:
        self._lang = lang
        self._client = client

    def _ensure_client(self) -> ChandraClient:
        if self._client is None:
            self._client = ChandraClient()
        return self._client

    def extract_from_image(
        self,
        image_path: Path,
        region_id: str,
        filename: str,
        physical_page_number: int,
        img_width: int,
        img_height: int,
        page_width_pt: float,
        page_height_pt: float,
        crop_origin_px: tuple[float, float] = (0.0, 0.0),
    ) -> dict[str, Any]:
        """Run Chandra OCR on an image or region crop and map coordinates back to PDF page."""
        client = self._ensure_client()
        payload = client.convert_image(
            image_path=image_path,
            mode=client.config.ocr_mode,
            extras=None,
            output_format="json",
        )
        blocks = normalize_chandra_ocr_blocks(
            payload=payload,
            region_id=region_id,
            filename=filename,
            physical_page_number=physical_page_number,
            img_width=img_width,
            img_height=img_height,
            page_width_pt=page_width_pt,
            page_height_pt=page_height_pt,
            crop_origin_px=crop_origin_px,
        )
        full_text = "\n".join(b["extracted_text"] for b in blocks if b.get("extracted_text"))
        return {
            "text": full_text,
            "blocks": blocks,
            "avg_confidence": None,
            "extraction_method": "chandra_ocr",
            "status": "success" if blocks else "empty",
        }


def match_ocr_blocks_to_bbox(
    page_blocks: list[dict[str, Any]],
    region_bbox_pt_tl: list[float] | None,
    used_block_ids: set[str],
) -> dict[str, Any]:
    """Match page-level OCR blocks to a layout region bbox without duplicating blocks."""
    if not page_blocks or region_bbox_pt_tl is None:
        return {
            "text": "",
            "blocks": [],
            "avg_confidence": None,
            "extraction_method": "chandra_ocr_page_cached",
            "status": "empty",
        }

    rx0, ry0, rx1, ry1 = (float(v) for v in region_bbox_pt_tl[:4])
    matched: list[dict[str, Any]] = []

    for blk in page_blocks:
        bid = blk.get("ocr_block_id", "")
        if bid in used_block_ids:
            continue
        bb = blk.get("bbox_pt_tl")
        if not bb or len(bb) < 4:
            continue
        bx0, by0, bx1, by1 = (float(v) for v in bb[:4])
        cx = (bx0 + bx1) / 2.0
        cy = (by0 + by1) / 2.0
        center_inside = (rx0 <= cx <= rx1) and (ry0 <= cy <= ry1)

        ix0 = max(rx0, bx0)
        iy0 = max(ry0, by0)
        ix1 = min(rx1, bx1)
        iy1 = min(ry1, by1)
        inter_area = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
        blk_area = max(1e-6, (bx1 - bx0) * (by1 - by0))
        overlap_ratio = inter_area / blk_area

        if center_inside or overlap_ratio >= 0.5:
            matched.append(blk)
            used_block_ids.add(bid)

    matched.sort(
        key=lambda b: (
            float(b["bbox_pt_tl"][1]) if b.get("bbox_pt_tl") else 0.0,
            float(b["bbox_pt_tl"][0]) if b.get("bbox_pt_tl") else 0.0,
        )
    )
    scores = [
        float(b["recognition_confidence"])
        for b in matched
        if b.get("recognition_confidence") is not None
    ]
    avg_conf = round(sum(scores) / len(scores), 4) if scores else None
    text = "\n".join(str(b.get("extracted_text", "")) for b in matched if b.get("extracted_text"))
    return {
        "text": text,
        "blocks": matched,
        "avg_confidence": avg_conf,
        "extraction_method": "chandra_ocr_page_cached",
        "status": "success" if matched else "empty",
    }
