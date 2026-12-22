"""Unit tests for Phase 9 (src/verification)."""

from __future__ import annotations

from src.verification.verifier import detect_conflicts, verify_evidence_support


def test_verify_evidence_support() -> None:
    ctx = "[1] (doc_1 | p.98 | ev_1)\nAmount locked is 10,08,558 crore."
    cits = [{"rank": 1, "chunk_id": "c1", "document_id": "doc_1", "pdf_page": 98}]

    ok = verify_evidence_support("The amount locked is 10,08,558 crore [1].", ctx, cits)
    assert ok["verified"] is True
    assert ok["decision"] == "answer"
    assert ok["unsupported_numbers"] == []

    bad = verify_evidence_support("The amount locked is 99,999 crore [1].", ctx, cits)
    assert bad["verified"] is False
    assert bad["reason"] == "unsupported_numeric_claims"
    assert bad["unsupported_numbers"] == ["99999"]

    bad_cit = verify_evidence_support("The amount locked is 10,08,558 crore [9].", ctx, cits)
    assert bad_cit["verified"] is False
    assert bad_cit["reason"] == "invalid_citation_reference"
    assert bad_cit["invalid_citations"] == [9]

    bad_unit = verify_evidence_support("The amount locked is 10,08,558 million [1].", ctx, cits)
    assert bad_unit["verified"] is False
    assert bad_unit["reason"] == "unsupported_units"
    assert bad_unit["unsupported_units"] == ["million"]


def test_detect_conflicts_across_documents() -> None:
    hits = [
        {"text": "In 2021-22 onion production was 31.7 million tonnes.", "metadata": {"document_id": "doc_a"}},
        {"text": "In 2021-22 onion production was 32.5 million tonnes.", "metadata": {"document_id": "doc_b"}},
    ]
    conflicts = detect_conflicts(hits)
    assert len(conflicts) == 1
    assert conflicts[0]["period"] == "2021-22"
    assert conflicts[0]["documents"] == ["doc_a", "doc_b"]

    unrelated = [
        {"text": "In FY24 retail inflation was 5.4 per cent.", "metadata": {"document_id": "doc_a"}},
        {"text": "In FY24 railway capital outlay was 240 crore.", "metadata": {"document_id": "doc_b"}},
    ]
    assert detect_conflicts(unrelated) == []
