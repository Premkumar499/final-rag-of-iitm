"""Pure text cleaning functions for Phase 3."""

from __future__ import annotations

import re
import unicodedata


def clean_prose(raw: str | None) -> str | None:
    """Normalize Unicode to NFC, unify line endings, and collapse horizontal whitespace.

    Preserves paragraph breaks, negative signs, superscripts, footnote markers,
    and non-ASCII scripts (e.g., Tamil, rupee symbol). Idempotent.
    """
    if raw is None:
        return None
    text = unicodedata.normalize("NFC", raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(
        re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.split("\n")
    )


def is_running_header_or_footer(
    content_type: str | None,
    clean_text: str | None,
    repeated_counts: dict[str, int],
    min_repeats: int = 3,
) -> bool:
    """Flag repeated running headers/footers as metadata without dropping them."""
    if content_type not in {"header", "footer"} or not clean_text:
        return False
    return repeated_counts.get(clean_text, 0) >= min_repeats
