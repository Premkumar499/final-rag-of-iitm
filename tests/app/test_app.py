"""Unit tests for Phase 10 backend (src/app)."""

from __future__ import annotations

import json
from pathlib import Path

from src.app.rag_pipeline import answer_query


class _MockEmbedder:
    model_name = "mock"

    def encode(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]


def test_answer_query_end_to_end(tmp_path: Path, monkeypatch) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    chunk = {
        "chunk_id": "c1",
        "experiment_id": "semantic_tfidf",
        "document_id": "doc_1",
        "type": "text_block",
        "text": "The Survey department undertook Ente Bhoomi with ₹26.80 crore.",
        "refs": [{"evidence_id": "ev_1", "pdf_page": 120}],
    }
    chunks_path.write_text(json.dumps(chunk) + "\n", encoding="utf-8")

    monkeypatch.setattr(
        "src.app.rag_pipeline.hybrid_search",
        lambda *a, **kw: [
            {
                "chunk_id": "c1",
                "text": chunk["text"],
                "metadata": {"document_id": "doc_1", "pdf_page": 120, "evidence_id": "ev_1"},
            }
        ],
    )

    res = answer_query(
        "What project did Survey department undertake?",
        chunks_path=chunks_path,
        embedder=_MockEmbedder(),
        generator_fn=lambda q, ctx: "The Survey department undertook Ente Bhoomi with ₹26.80 crore [1].",
    )
    assert "Ente Bhoomi" in res["answer"]
    assert res["verification"]["verified"] is True
    assert len(res["citations"]) == 1


def test_render_citation_highlight() -> None:
    from src.app.highlighter import render_citation_highlight

    img = render_citation_highlight(
        document_id="doc_39711c2bb119",
        pdf_page=6,
        bbox=[50.0, 100.0, 400.0, 300.0],
        data_dir=Path("Data"),
        dpi=72,
    )
    assert img.width > 0 and img.height > 0

