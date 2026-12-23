"""Query normalization and structured hint extraction."""

from __future__ import annotations

import re
from typing import Any

from langsmith import traceable


def decompose_query(clean_query: str) -> list[str]:
    """Decompose multi-entity/combined questions into sub-queries for retrieval."""
    if re.search(r"\b(combined|total|sum|both|difference)\b", clean_query, re.IGNORECASE) and " and " in clean_query.lower():
        parts = [p.strip() for p in re.split(r"\band\b", clean_query, flags=re.IGNORECASE) if p.strip()]
        if len(parts) >= 2:
            return [clean_query] + parts
    return [clean_query]

_TABLE_RE = re.compile(r"\bTable\s+([0-9]+(?:\.[0-9]+)?)\b", re.IGNORECASE)
_CHART_RE = re.compile(r"\bChart\s+([IVXLC0-9]+(?:\.[0-9]+)?)\b", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(20[0-9]{2}[–-][0-9]{2}|FY[0-9]{2})\b", re.IGNORECASE)


_DOC_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bkerala\s+budget\s+in\s+brief\b", re.IGNORECASE), "doc_1019cab4197c"),
    (re.compile(r"\bkerala\s+budget\s+speech\b", re.IGNORECASE), "doc_6886c2cff82d"),
    (re.compile(r"\bcag\s+report\s*(?:no\.?)?\s*32\b", re.IGNORECASE), "doc_ec9a6d31fa0d"),
    (re.compile(r"\bcag\s+report\s*(?:no\.?)?\s*8\b", re.IGNORECASE), "doc_5fd158addb6a"),
    (re.compile(r"\bsikkim\b", re.IGNORECASE), "doc_bab0baff7ade"),
]


_FOLLOWUP_RE = re.compile(
    r"\b(same period|that value|those values|the previous report|that report|earlier figure|above table|this figure)\b",
    re.IGNORECASE,
)


@traceable(name="context.analyze_query", run_type="chain")
def analyze_query(
    raw_query: str,
    prior_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize query, detect follow-ups, and extract structured hints from query/prior context."""
    cleaned = " ".join(raw_query.strip().split())
    tables = _TABLE_RE.findall(cleaned)
    charts = _CHART_RE.findall(cleaned)
    periods = _YEAR_RE.findall(cleaned)
    is_followup = bool(_FOLLOWUP_RE.search(cleaned))
    document_id = next((doc_id for pat, doc_id in _DOC_ALIASES if pat.search(cleaned)), None)

    inherited_from_prior = False
    if is_followup and prior_context:
        if not document_id and prior_context.get("document_id"):
            document_id = prior_context["document_id"]
            inherited_from_prior = True
        if not periods and prior_context.get("periods"):
            periods = list(prior_context["periods"])
            inherited_from_prior = True

    return {
        "raw_query": raw_query,
        "clean_query": cleaned,
        "sub_queries": decompose_query(cleaned),
        "table_refs": tables,
        "chart_refs": charts,
        "periods": periods,
        "document_id": document_id,
        "is_standalone": not is_followup,
        "needs_prior_context": is_followup and not inherited_from_prior,
    }
