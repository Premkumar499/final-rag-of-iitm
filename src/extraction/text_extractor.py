"""Native PDF text extractor using pypdfium2.

Extracts machine-readable text and bounding boxes without semantic rewriting,
summarization, or final cleaning.
"""

from __future__ import annotations

from typing import Sequence

import pypdfium2 as pdfium

from src.extraction.coordinates import clamp_bbox, pdfium_bottom_left_to_top_left


def extract_native_text_in_bbox(
    page: pdfium.PdfPage,
    bbox_pt_tl: Sequence[float] | None,
    page_width_pt: float,
    page_height_pt: float,
) -> dict:
    """Extract native PDF text within a top-left PDF-point bounding box.

    If bbox_pt_tl is None, extracts the full page's native text and computes
    the union bounding box of text rectangles if available.
    """
    textpage = page.get_textpage()
    try:
        if bbox_pt_tl is None:
            text = textpage.get_text_bounded() or ""
            rects = _collect_text_rects(textpage, page_width_pt, page_height_pt)
            union_bbox = _union_rects(rects, page_width_pt, page_height_pt)
            return {
                "text": text,
                "char_count": len(text.strip()),
                "bbox_pt_tl": union_bbox,
                "extraction_method": "pdfium_text",
                "status": "success" if text.strip() else "empty",
            }

        x0, y0, x1, y1 = (float(v) for v in bbox_pt_tl[:4])
        # Convert top-left PDF points back to PDFium bottom-left coordinates
        bl_left = max(0.0, x0)
        bl_right = min(page_width_pt, x1)
        bl_bottom = max(0.0, page_height_pt - y1)
        bl_top = min(page_height_pt, page_height_pt - y0)

        if bl_right <= bl_left or bl_top <= bl_bottom:
            return {
                "text": "",
                "char_count": 0,
                "bbox_pt_tl": clamp_bbox(bbox_pt_tl, page_width_pt, page_height_pt),
                "extraction_method": "pdfium_text",
                "status": "empty",
            }

        text = textpage.get_text_bounded(
            left=bl_left,
            bottom=bl_bottom,
            right=bl_right,
            top=bl_top,
        ) or ""
        return {
            "text": text,
            "char_count": len(text.strip()),
            "bbox_pt_tl": clamp_bbox(bbox_pt_tl, page_width_pt, page_height_pt),
            "extraction_method": "pdfium_text",
            "status": "success" if text.strip() else "empty",
        }
    finally:
        textpage.close()


def _collect_text_rects(
    textpage: pdfium.PdfTextPage,
    page_width_pt: float,
    page_height_pt: float,
) -> list[list[float]]:
    rects: list[list[float]] = []
    try:
        n_rects = textpage.count_rects()
        for idx in range(n_rects):
            rect = textpage.get_rect(idx)
            rects.append(pdfium_bottom_left_to_top_left(rect, page_width_pt, page_height_pt))
    except Exception:
        return []
    return rects


def _union_rects(
    rects: list[list[float]],
    page_width_pt: float,
    page_height_pt: float,
) -> list[float] | None:
    if not rects:
        return None
    x0 = min(r[0] for r in rects)
    y0 = min(r[1] for r in rects)
    x1 = max(r[2] for r in rects)
    y1 = max(r[3] for r in rects)
    return clamp_bbox([x0, y0, x1, y1], page_width_pt, page_height_pt)
