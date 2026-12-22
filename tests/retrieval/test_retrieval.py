"""Unit tests for Phase 6 (src/retrieval)."""

from __future__ import annotations

import json
from pathlib import Path

from src.retrieval.evaluation import evaluate_retrieval, score_single_query
from src.retrieval.hybrid import reciprocal_rank_fusion
from src.retrieval.lexical import LexicalRetriever


def test_lexical_retriever_and_rrf(tmp_path: Path) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    chunks = [
        {
            "chunk_id": "c1",
            "experiment_id": "semantic_tfidf",
            "document_id": "doc_1",
            "type": "text_block",
            "text": "Amount locked under appeal is ₹10,08,558 crore in Table 6.1.",
            "refs": [{"evidence_id": "ev_1", "pdf_page": 98}],
        },
        {
            "chunk_id": "c2",
            "experiment_id": "semantic_tfidf",
            "document_id": "doc_2",
            "type": "text_block",
            "text": "Kerala budget speech registration revenue ₹32 crore.",
            "refs": [{"evidence_id": "ev_2", "pdf_page": 120}],
        },
    ]
    chunks_path.write_text("\n".join(json.dumps(c) for c in chunks) + "\n", encoding="utf-8")

    lex = LexicalRetriever(chunks_path)
    hits = lex.search("Table 6.1 appeal", top_k=2)
    assert len(hits) == 1
    assert hits[0]["chunk_id"] == "c1"

    fused = reciprocal_rank_fusion([hits, [{"chunk_id": "c2", "text": "x"}, hits[0]]], top_k=2)
    assert fused[0]["chunk_id"] == "c1"
    assert fused[0]["source"] == "hybrid"


def test_evaluation_sanity_bounds() -> None:
    zero_scores = score_single_query(
        [{"chunk_id": "x", "metadata": {"document_id": "other", "pdf_page": 1}}],
        {"document_id": "doc_1", "pdf_page": 98},
        k=5,
    )
    assert all(v == 0.0 for v in zero_scores.values())

    queries = [
        {"query": "q1", "expected": {"document_id": "doc_1", "pdf_page": 1}},
        {"query": "q2", "expected": {"document_id": "doc_2", "pdf_page": 2}},
    ]
    def mock_search(q: str, k: int):
        if q == "q1":
            return [
                {"chunk_id": "a", "metadata": {"document_id": "doc_1", "pdf_page": 1}},
                {"chunk_id": "b", "metadata": {"document_id": "doc_1", "pdf_page": 1}},
            ]
        return [{"chunk_id": "c", "metadata": {"document_id": "wrong", "pdf_page": 9}}]

    res = evaluate_retrieval(queries, mock_search, k=5)
    agg = res["aggregate"]
    assert agg["HitRate@5"] == 0.5
    assert agg["MAP@5"] <= agg["HitRate@5"]
    assert agg["NDCG@5"] <= agg["HitRate@5"]


def test_lexical_excludes_headers_and_footers(tmp_path: Path) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    chunks = [
        {"chunk_id": "h1", "type": "header", "text": "Economic Survey 2024-25", "refs": [{}]},
        {"chunk_id": "f1", "type": "footer", "text": "126", "refs": [{}]},
        {"chunk_id": "b1", "type": "text_block", "text": "Economic Survey onion production", "refs": [{}]},
    ]
    chunks_path.write_text("\n".join(json.dumps(c) for c in chunks) + "\n", encoding="utf-8")
    lex = LexicalRetriever(chunks_path)
    hits = lex.search("Economic Survey 126", top_k=5)
    assert [h["chunk_id"] for h in hits] == ["b1"]


def test_unresolved_queries_excluded_from_denominator() -> None:
    queries = [
        {"query": "q1", "expected": {"document_id": "doc_1", "pdf_page": 1}},
        {
            "query": "q5_unresolved",
            "expected": {"document_id": "doc_6886c2cff82d", "pdf_page": 120},
            "status": "unresolved",
            "reason": "expected_values_not_found_in_source",
        },
    ]

    def mock_search(q: str, k: int):
        return [{"chunk_id": "a", "metadata": {"document_id": "doc_1", "pdf_page": 1}}]

    res = evaluate_retrieval(queries, mock_search, k=5)
    assert res["denominator"] == 1
    assert res["unresolved_count"] == 1
    assert res["aggregate"]["HitRate@5"] == 1.0
    assert res["unresolved_cases"][0]["query"] == "q5_unresolved"


def test_independent_denominator_and_separate_buckets() -> None:
    # 3 hits on the same page with total_relevant=1 must not change the denominator to 3
    s = score_single_query(
        [
            {"chunk_id": "a", "metadata": {"document_id": "doc_1", "pdf_page": 1}},
            {"chunk_id": "b", "metadata": {"document_id": "doc_1", "pdf_page": 1}},
            {"chunk_id": "c", "metadata": {"document_id": "doc_1", "pdf_page": 1}},
        ],
        {"document_id": "doc_1", "pdf_page": 1},
        k=5,
        total_relevant=1,
    )
    assert s["Recall@5"] == 1.0
    assert s["MAP@5"] == 1.0
    assert s["NDCG@5"] == 1.0

    # Multi-target conflict / two-doc recall checks distinct targets
    mt = score_single_query(
        [{"chunk_id": "a", "metadata": {"document_id": "doc_1", "pdf_page": 49}}],
        {
            "targets": [
                {"document_id": "doc_1", "pdf_page": 49},
                {"document_id": "doc_2", "pdf_page": 46},
            ]
        },
        k=5,
    )
    assert mt["HitRate@5"] == 1.0
    assert mt["Recall@5"] == 0.5

    queries = [
        {"id": "q_ans", "query": "ans", "status": "answer", "expected": {"document_id": "doc_1", "pdf_page": 1}},
        {"id": "q_ref", "query": "ref", "status": "refuse"},
        {"id": "q_conf", "query": "conf", "status": "conflict", "expected": {"targets": [{"document_id": "doc_1", "pdf_page": 1}, {"document_id": "doc_2", "pdf_page": 2}]}},
        {"id": "q_err", "query": "err", "status": "answer", "expected": {"document_id": "doc_1", "pdf_page": 1}},
    ]

    def mock_search(q: str, k: int):
        if q == "err":
            raise RuntimeError("backend timeout")
        return [{"chunk_id": "x", "metadata": {"document_id": "doc_1", "pdf_page": 1}}]

    res = evaluate_retrieval(queries, mock_search, k=5)
    assert res["denominator"] == 2
    assert res["refuse_count"] == 1
    assert res["conflict_count"] == 1
    assert res["error_count"] == 1
    assert res["error_cases"][0]["id"] == "q_err"
