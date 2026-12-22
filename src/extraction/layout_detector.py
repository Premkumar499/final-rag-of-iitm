"""Document layout detection using PaddleOCR LayoutDetection (PP-DocLayout_plus-L)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.extraction.coordinates import (
    clamp_bbox,
    image_px_to_pdf_pt_tl,
    pdf_pt_tl_to_normalized,
)
from src.extraction.extraction_router import map_layout_label


@dataclass
class DetectedRegion:
    """A single detected layout region on a PDF page."""

    region_id: str
    document_id: str
    filename: str
    physical_page_number: int
    raw_label: str
    content_type: str
    bbox_px: list[float]
    bbox_pt_tl: list[float] | None
    bbox_norm: list[float] | None
    coordinate_system: str
    page_dimensions: dict[str, float]
    reading_order: int
    detection_method: str
    confidence: float | None
    verification_status: str = "unverified"


class LayoutDetector:
    """Lazy-initialized wrapper around PaddleOCR LayoutDetection."""

    def __init__(self, threshold: float | None = None) -> None:
        self._threshold = threshold
        self._model: Any = None

    def _ensure_model(self) -> Any:
        if self._model is None:
            os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
            from paddleocr import LayoutDetection

            kwargs: dict[str, Any] = {}
            if self._threshold is not None:
                kwargs["threshold"] = self._threshold
            self._model = LayoutDetection(**kwargs)
        return self._model

    def detect_regions(
        self,
        image_path: Path,
        img_width: int,
        img_height: int,
        page_width_pt: float,
        page_height_pt: float,
        document_id: str,
        filename: str,
        physical_page_number: int,
    ) -> list[DetectedRegion]:
        """Run layout detection on a rendered page image and return sorted regions."""
        model = self._ensure_model()
        results = list(model.predict(str(image_path)))

        raw_boxes: list[dict[str, Any]] = []
        for res in results:
            boxes = res.get("boxes", []) if isinstance(res, dict) else []
            for box in boxes:
                coord = box.get("coordinate")
                if coord is None or len(coord) < 4:
                    continue
                raw_boxes.append(box)

        # Sort top-to-bottom, then left-to-right for reading order
        raw_boxes.sort(key=lambda b: (float(b["coordinate"][1]), float(b["coordinate"][0])))

        regions: list[DetectedRegion] = []
        for idx, box in enumerate(raw_boxes, start=1):
            raw_label = str(box.get("label", "unknown"))
            content_type = map_layout_label(raw_label)
            bbox_px = clamp_bbox(
                [float(v) for v in box["coordinate"][:4]],
                float(img_width),
                float(img_height),
            )
            bbox_pt_tl = image_px_to_pdf_pt_tl(
                bbox_px,
                img_width=img_width,
                img_height=img_height,
                page_width_pt=page_width_pt,
                page_height_pt=page_height_pt,
            )
            bbox_norm = pdf_pt_tl_to_normalized(bbox_pt_tl, page_width_pt, page_height_pt)
            score_val = box.get("score")
            confidence = round(float(score_val), 4) if score_val is not None else None

            regions.append(
                DetectedRegion(
                    region_id=f"{document_id}_p{physical_page_number:04d}_r{idx:03d}",
                    document_id=document_id,
                    filename=filename,
                    physical_page_number=physical_page_number,
                    raw_label=raw_label,
                    content_type=content_type,
                    bbox_px=bbox_px,
                    bbox_pt_tl=bbox_pt_tl,
                    bbox_norm=bbox_norm,
                    coordinate_system="pdf_pt_tl",
                    page_dimensions={
                        "width": round(float(page_width_pt), 2),
                        "height": round(float(page_height_pt), 2),
                    },
                    reading_order=idx,
                    detection_method="PP-DocLayout_plus-L",
                    confidence=confidence,
                    verification_status="unverified",
                )
            )
        return regions
