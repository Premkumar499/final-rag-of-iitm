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
