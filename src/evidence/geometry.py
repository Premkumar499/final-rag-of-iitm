"""Bounding box and local asset path validation."""

from __future__ import annotations

import math
from pathlib import Path


def validate_bbox(
    bbox: list[float] | tuple[float, ...] | None,
    page_width: float | None,
    page_height: float | None,
) -> tuple[bool, str | None]:
    """Validate box as [x0, y0, x1, y1] with 0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height."""
    if bbox is None:
        return False, "missing_bbox"
    if len(bbox) != 4:
        return False, "invalid_bbox_length"
    if page_width is None or page_height is None or page_width <= 0 or page_height <= 0:
        return False, "invalid_page_dimensions"
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in bbox):
        return False, "non_finite_bbox"

    x0, y0, x1, y1 = bbox
    if not (0 <= x0 < x1 <= page_width and 0 <= y0 < y1 <= page_height):
        return False, "bbox_out_of_bounds"
    return True, None


def resolve_asset_path(
    raw_path: str | None,
    input_root: Path,
) -> tuple[Path | None, str | None]:
    """Resolve an asset path under input_root, rejecting escaping paths.

    Handles Phase 2 paths prefixed with 'data/extracted/' or 'Data/extracted/'.
    """
    if not raw_path:
        return None, None

    rel = raw_path.replace("\\", "/").lstrip("/")
    for prefix in ("data/extracted/", "Data/extracted/"):
        if rel.startswith(prefix):
            rel = rel[len(prefix) :]
            break

    root_resolved = input_root.resolve()
    candidate = (root_resolved / rel).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        return None, "escaping_asset_path"

    if not candidate.exists():
        return candidate, "missing_asset_file"
    return candidate, None
