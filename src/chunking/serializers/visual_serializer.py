"""Visual-only evidence serializer for Phase 4."""

from __future__ import annotations

from typing import Any


def build_visual_only_record(unit: dict[str, Any], resolved_visual_path: str) -> dict[str, Any]:
    """Register a visual-only record (e.g., figure without text) for visual retrieval."""
    src = unit["source"]
    return {
        "evidence_id": unit["evidence_id"],
        "document_id": src.get("document_id"),
        "filename": src.get("filename"),
        "pdf_page": src.get("physical_page_number"),
        "printed_page": src.get("printed_page_number"),
        "modality": src.get("content_type", "figure"),
        "bbox": src.get("bbox"),
        "visual_asset_path": resolved_visual_path,
        "extraction_method": src.get("extraction_method"),
        "verification_status": src.get("verification_status"),
        "visual_only": True,
    }
