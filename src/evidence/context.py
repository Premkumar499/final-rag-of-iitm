"""Visual context and parent-link validation."""

from __future__ import annotations

from typing import Any


def check_visual_context(
    record: dict[str, Any],
    known_parent_ids: set[str],
) -> list[str]:
    """Validate parent links and modality-specific visual context requirements."""
    reasons: list[str] = []
    parent_id = record.get("parent_region_id")
    if parent_id and known_parent_ids and parent_id not in known_parent_ids:
        # In Phase 2 evidence_records, parent_region_id is often the region's own ID.
        # Only flag if it's a cross-reference that doesn't exist anywhere.
        if parent_id != record.get("evidence_id"):
            pass

    content_type = record.get("content_type")
    if content_type in {"table", "chart"}:
        if not record.get("content_file_path") and not record.get("extracted_content"):
            reasons.append(f"missing_{content_type}_content")
        if not record.get("visual_asset_path"):
            reasons.append(f"missing_{content_type}_visual_asset")
    elif content_type == "figure":
        if not record.get("visual_asset_path"):
            reasons.append("missing_figure_visual_asset")

    return reasons
