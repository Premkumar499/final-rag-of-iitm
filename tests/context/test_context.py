"""Unit tests for Phase 8 (src/context)."""

from __future__ import annotations

from src.context.context_builder import build_context
from src.context.query_understanding import analyze_query


def test_analyze_query_extracts_hints() -> None:
    q = "  In Table 6.1 and Chart IV.12, what happened in 2021-22 and FY23?  "
    info = analyze_query(q)
    assert info["clean_query"] == "In Table 6.1 and Chart IV.12, what happened in 2021-22 and FY23?"
    assert info["table_refs"] == ["6.1"]
    assert info["chart_refs"] == ["IV.12"]
    assert info["periods"] == ["2021-22", "FY23"]


def test_build_context_deduplicates_and_respects_budget() -> None:
    hits = [
        {"chunk_id": "c1", "text": "First chunk.", "metadata": {"document_id": "d1", "pdf_page": 6, "evidence_id": "e1"}},
        {"chunk_id": "c1", "text": "First chunk.", "metadata": {"document_id": "d1", "pdf_page": 6, "evidence_id": "e1"}},
        {"chunk_id": "c2", "text": "Second chunk " * 20, "metadata": {"document_id": "d2", "pdf_page": 98, "evidence_id": "e2"}},
    ]
    ctx = build_context(hits, max_chars=80)
    assert ctx["used_chunks"] == 1
    assert len(ctx["citations"]) == 1
    assert "[1] (d1 | p.6 | e1)" in ctx["context_text"]


def test_analyze_query_detects_followup_and_inherits_prior_context() -> None:
    q = "What was that value in the same period?"
    no_prior = analyze_query(q)
    assert no_prior["is_standalone"] is False
    assert no_prior["needs_prior_context"] is True

    with_prior = analyze_query(q, prior_context={"document_id": "doc_5fd158addb6a", "periods": ["FY24"]})
    assert with_prior["is_standalone"] is False
    assert with_prior["needs_prior_context"] is False
    assert with_prior["document_id"] == "doc_5fd158addb6a"
    assert with_prior["periods"] == ["FY24"]
