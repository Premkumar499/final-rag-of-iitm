"""Lexical TF-IDF retriever over Phase 4 chunks.jsonl."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langsmith import traceable
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class LexicalRetriever:
    """In-memory TF-IDF retriever over a Phase 4 chunks.jsonl file."""

    def __init__(self, chunks_path: Path, exclude_types: set[str] | None = None) -> None:
        self.exclude_types = exclude_types if exclude_types is not None else {"header", "footer"}
        self.chunks: list[dict[str, Any]] = []
        with open(chunks_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    c = json.loads(line)
                    if c.get("type") in self.exclude_types:
                        continue
                    self.chunks.append(c)

        self.texts = [c.get("text") or "" for c in self.chunks]
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(self.texts) if self.texts else None

    @traceable(name="retrieval.lexical_search", run_type="retriever")
    def search(
        self, query: str, top_k: int = 10, document_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Return top-k lexical matches, optionally filtered by document_id."""
        if self.matrix is None or not self.chunks:
            return []
        q_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self.matrix)[0]
        top_indices = sims.argsort()[::-1]

        hits: list[dict[str, Any]] = []
        for idx in top_indices:
            score = float(sims[idx])
            if score <= 0:
                break
            c = self.chunks[int(idx)]
            if document_id and c.get("document_id") != document_id:
                continue
            ref = (c.get("refs") or [{}])[0]
            hits.append(
                {
                    "chunk_id": c["chunk_id"],
                    "score": round(score, 6),
                    "text": c.get("text") or "",
                    "metadata": {
                        "experiment_id": c.get("experiment_id", ""),
                        "document_id": c.get("document_id", ""),
                        "type": c.get("type", ""),
                        "evidence_id": ref.get("evidence_id", ""),
                        "pdf_page": ref.get("pdf_page", 0),
                    },
                    "source": "lexical",
                }
            )
            if len(hits) >= top_k:
                break
        return hits
