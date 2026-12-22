"""Coordinate system conventions and transformations for Phase 2 extraction.

Standardized Coordinate Convention:
- `pdf_pt_tl`: PDF points with origin (0, 0) at top-left of the displayed page
  (accounting for PDF rotation). Bounding box order: [x0, y0, x1, y1].
- `image_px_tl`: Rendered image pixels with origin (0, 0) at top-left.
  Bounding box order: [x0, y0, x1, y1].
- `normalized_tl`: Normalized [0.0, 1.0] with origin (0, 0) at top-left.
  Bounding box order: [x0, y0, x1, y1].
"""

from __future__ import annotations

from typing import Sequence


def clamp_bbox(
    bbox: Sequence[float],
    max_width: float,
    max_height: float,
) -> list[float]:
    """Clamp [x0, y0, x1, y1] to [0, max_width] x [0, max_height] and ensure x0 <= x1, y0 <= y1."""
    x0, y0, x1, y1 = (float(v) for v in bbox[:4])
    x0, x1 = sorted((max(0.0, min(x0, max_width)), max(0.0, min(x1, max_width))))
    y0, y1 = sorted((max(0.0, min(y0, max_height)), max(0.0, min(y1, max_height))))
    return [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]


def image_px_to_pdf_pt_tl(
    bbox_px: Sequence[float],
    img_width: int,
    img_height: int,
    page_width_pt: float,
    page_height_pt: float,
) -> list[float] | None:
    """Convert rendered image pixel bbox [x0, y0, x1, y1] to top-left PDF points."""
    if img_width <= 0 or img_height <= 0 or page_width_pt <= 0 or page_height_pt <= 0:
        return None
    sx = page_width_pt / float(img_width)
    sy = page_height_pt / float(img_height)
    x0, y0, x1, y1 = (float(v) for v in bbox_px[:4])
    return clamp_bbox([x0 * sx, y0 * sy, x1 * sx, y1 * sy], page_width_pt, page_height_pt)


def pdf_pt_tl_to_normalized(
    bbox_pt: Sequence[float] | None,
    page_width_pt: float,
    page_height_pt: float,
) -> list[float] | None:
    """Convert top-left PDF points bbox to [0.0, 1.0] normalized top-left bbox."""
    if bbox_pt is None or page_width_pt <= 0 or page_height_pt <= 0:
        return None
    x0, y0, x1, y1 = (float(v) for v in bbox_pt[:4])
    return [
        round(max(0.0, min(x0 / page_width_pt, 1.0)), 6),
        round(max(0.0, min(y0 / page_height_pt, 1.0)), 6),
        round(max(0.0, min(x1 / page_width_pt, 1.0)), 6),
        round(max(0.0, min(y1 / page_height_pt, 1.0)), 6),
    ]


def crop_local_to_full_image_px(
    local_bbox_px: Sequence[float],
    crop_origin_px: tuple[float, float],
) -> list[float]:
    """Map a bbox in a cropped image back to the full rendered page image."""
    ox, oy = crop_origin_px
    x0, y0, x1, y1 = (float(v) for v in local_bbox_px[:4])
    return [round(x0 + ox, 2), round(y0 + oy, 2), round(x1 + ox, 2), round(y1 + oy, 2)]


def pdfium_bottom_left_to_top_left(
    bbox_bl: Sequence[float],
    page_width_pt: float,
    page_height_pt: float,
) -> list[float]:
    """Convert PDFium bottom-left [left, bottom, right, top] to top-left [x0, y0, x1, y1]."""
    left, bottom, right, top = (float(v) for v in bbox_bl[:4])
    y0 = page_height_pt - top
    y1 = page_height_pt - bottom
    return clamp_bbox([left, y0, right, y1], page_width_pt, page_height_pt)
