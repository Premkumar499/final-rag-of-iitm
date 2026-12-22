"""Dynamic extraction router for Phase 2.

Maps detected layout labels to internal content types and routes each region
to the appropriate extraction method based on page/region characteristics.
"""

from __future__ import annotations

from dataclasses import dataclass

# Mapping from PP-DocLayout / PP-StructureV3 labels to internal content types.
# Unknown labels map to "unknown" rather than inventing predictions.
LAYOUT_LABEL_MAP: dict[str, str] = {
    "doc_title": "title",
    "title": "title",
    "paragraph_title": "section_heading",
    "section_heading": "section_heading",
    "text": "text_block",
    "paragraph": "text_block",
    "abstract": "text_block",
    "content": "text_block",
    "reference": "text_block",
    "aside_text": "text_block",
    "footnote": "text_block",
    "figure_title": "caption",
    "table_title": "caption",
    "caption": "caption",
    "formula": "formula",
    "header": "header",
    "footer": "footer",
    "number": "footer",
    "table": "table",
    "chart": "chart",
    "figure": "figure",
    "image": "figure",
    "blank": "blank",
}


def map_layout_label(raw_label: str) -> str:
    """Map a raw layout detector label to an internal content type."""
    normalized = raw_label.strip().lower()
    return LAYOUT_LABEL_MAP.get(normalized, "unknown")


@dataclass(frozen=True)
class RouteDecision:
    """Extraction routing decision for a single region."""

    content_type: str
    primary_method: str
    fallback_method: str | None
    reason: str


class ExtractionRouter:
    """Selects primary and fallback extractors per region."""

    def route(
        self,
        content_type: str,
        page_has_native_text: bool,
        region_has_native_text: bool | None = None,
    ) -> RouteDecision:
        """Route a detected region to its primary and fallback extraction methods."""
        use_native = (
            region_has_native_text
            if region_has_native_text is not None
            else page_has_native_text
        )

        if content_type in ("title", "section_heading", "text_block", "caption", "header", "footer", "formula"):
            if use_native:
                return RouteDecision(
                    content_type=content_type,
                    primary_method="pdfium_text",
                    fallback_method="paddleocr",
                    reason="native_text_available_for_region",
                )
            return RouteDecision(
                content_type=content_type,
                primary_method="paddleocr",
                fallback_method=None,
                reason="no_usable_native_text_requires_ocr",
            )

        if content_type == "table":
            if use_native:
                return RouteDecision(
                    content_type="table",
                    primary_method="pdfplumber_table",
                    fallback_method="pp_structure_table",
                    reason="native_pdf_table_preferred",
                )
            return RouteDecision(
                content_type="table",
                primary_method="pp_structure_table",
                fallback_method=None,
                reason="scanned_or_image_table_requires_structure_recognition",
            )

        if content_type == "chart":
            return RouteDecision(
                content_type="chart",
                primary_method="pp_chart2table",
                fallback_method="paddleocr_chart_fallback",
                reason="chart_region_routed_to_chart_parser",
            )

        if content_type == "figure":
            return RouteDecision(
                content_type="figure",
                primary_method="preserve_image",
                fallback_method=None,
                reason="figure_or_image_region_preserved",
            )

        if content_type == "blank":
            return RouteDecision(
                content_type="blank",
                primary_method="skip_blank",
                fallback_method=None,
                reason="verified_blank_region",
            )

        return RouteDecision(
            content_type="unknown",
            primary_method="record_unknown",
            fallback_method=None,
            reason="unrecognized_or_ambiguous_region_type",
        )
