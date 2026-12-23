"""Evidence verification and cross-source conflict detection."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from langsmith import traceable

_NUM_RE = re.compile(r"\b[0-9]+(?:,[0-9]{2,3})*(?:\.[0-9]+)?\b")
_CIT_RE = re.compile(r"\[(\d+)\]")
_UNIT_RE = re.compile(
    r"\b(crore|lakh|million tonnes|million|billion|percentage points|per cent|%|mm|cm|km|usd|inr|₹)\b",
    re.IGNORECASE,
)
_REFUSAL_RE = re.compile(
    r"\b(not explicitly listed|not available|cannot be determined|not provided in the context)\b",
    re.IGNORECASE,
)
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "were", "was", "are",
    "have", "has", "had", "into", "over", "under", "total", "per", "cent",
    "crore", "million", "billion", "lakh", "india", "year", "years",
}


def _normalize_unit(u: str) -> str:
    low = u.lower().strip()
    if low in {"%", "per cent"}:
        return "percent"
    if low in {"₹", "inr"}:
        return "inr"
    return low


@traceable(name="verification.verify_evidence_support", run_type="chain")
def verify_evidence_support(
    answer_text: str,
    context_text: str,
    citations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify non-refusal, citation validity, numeric grounding, and unit consistency."""
    if not citations or not context_text.strip():
        return {
            "verified": False,
            "decision": "refuse",
            "reason": "no_supporting_context",
            "unsupported_numbers": [],
            "unsupported_units": [],
            "invalid_citations": [],
        }

    if _REFUSAL_RE.search(answer_text):
        return {
            "verified": False,
            "decision": "refuse",
            "reason": "refusal_insufficient_evidence",
            "unsupported_numbers": [],
            "unsupported_units": [],
            "invalid_citations": [],
        }

    valid_ranks = {int(c["rank"]) for c in citations if "rank" in c}
    cited_ranks = [int(m) for m in _CIT_RE.findall(answer_text)]
    invalid_cits = [r for r in cited_ranks if valid_ranks and r not in valid_ranks]

    # Exclude inline citation markers like [1] when checking numeric grounding
    ans_without_cits = _CIT_RE.sub("", answer_text)
    ctx_nums = set(_NUM_RE.findall(context_text.replace(",", "")))
    ans_nums = _NUM_RE.findall(ans_without_cits.replace(",", ""))
    unsupported = [n for n in ans_nums if n not in ctx_nums]

    ctx_units = {_normalize_unit(u) for u in _UNIT_RE.findall(context_text)}
    ans_units = {_normalize_unit(u) for u in _UNIT_RE.findall(ans_without_cits)}
    unsupported_units = sorted(u for u in ans_units if u not in ctx_units)

    if invalid_cits:
        reason = "invalid_citation_reference"
    elif unsupported:
        reason = "unsupported_numeric_claims"
    elif unsupported_units:
        reason = "unsupported_units"
    else:
        reason = "ok"

    verified = reason == "ok"
    return {
        "verified": verified,
        "decision": "answer" if verified else "refuse",
        "reason": reason,
        "unsupported_numbers": unsupported,
        "unsupported_units": unsupported_units,
        "invalid_citations": invalid_cits,
        "citation_count": len(citations),
    }


def _topic_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z]{4,}", text.lower())
    return {w for w in words if w not in _STOPWORDS}


@traceable(name="verification.detect_conflicts", run_type="chain")
def detect_conflicts(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flag potential numeric conflicts across different documents for the same period and topic."""
    period_re = re.compile(r"\b(20[0-9]{2}[–-][0-9]{2}|FY[0-9]{2})\b")
    entries_by_period: dict[str, list[tuple[str, set[str], set[str]]]] = defaultdict(list)

    for h in hits:
        text = h.get("text") or ""
        doc_id = (h.get("metadata") or {}).get("document_id", "unknown")
        periods = period_re.findall(text)
        nums = {n.replace(",", "") for n in _NUM_RE.findall(text)}
        topics = _topic_tokens(text)
        for p in set(periods):
            p_clean = {n for n in nums if n not in p}
            if p_clean and topics:
                entries_by_period[p].append((doc_id, p_clean, topics))

    conflicts: list[dict[str, Any]] = []
    for p, items in entries_by_period.items():
        conflict_docs: set[str] = set()
        conflict_vals: set[str] = set()
        for i in range(len(items)):
            d1, n1, t1 = items[i]
            for j in range(i + 1, len(items)):
                d2, n2, t2 = items[j]
                if d1 == d2:
                    continue
                # Require meaningful topic overlap so unrelated metrics do not false-positive
                if len(t1 & t2) >= 2 and n1 != n2:
                    conflict_docs.update([d1, d2])
                    conflict_vals.update(n1 | n2)
        if conflict_docs:
            conflicts.append(
                {
                    "period": p,
                    "documents": sorted(conflict_docs),
                    "distinct_values_count": len(conflict_vals),
                }
            )
    return conflicts
