"""Hybrid retrieval combining dense and lexical results via Reciprocal Rank Fusion."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from langsmith import traceable

from src.retrieval.dense import dense_search
from src.retrieval.lexical import LexicalRetriever

_LEXICAL_CACHE: dict[Path, LexicalRetriever] = {}


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]],
    k: int = 60,
    top_k: int = 10,
) -> list[dict[str, Any]]:
    """Fuse multiple ranked result lists using Reciprocal Rank Fusion (RRF)."""
    scores: dict[str, float] = {}
    items: dict[str, dict[str, Any]] = {}

    for rlist in ranked_lists:
        for rank, item in enumerate(rlist, start=1):
            cid = item["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
            if cid not in items:
                items[cid] = dict(item)

    fused = []
    for cid, rrf_score in sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]:
        entry = dict(items[cid])
        entry["rrf_score"] = round(rrf_score, 6)
        entry["source"] = "hybrid"
        fused.append(entry)
    return fused


@traceable(
    name="retrieval.hybrid_search",
    run_type="retriever",
    process_inputs=lambda d: {
        "query": d.get("query"),
        "collection_name": d.get("collection_name"),
        "top_k": d.get("top_k"),
        "document_id": d.get("document_id"),
    },
)
def hybrid_search(
    query: str,
    chroma_dir: Path,
    chunks_path: Path,
    collection_name: str = "semantic_tfidf",
    top_k: int = 10,
    embedder: Any = None,
    document_id: str | None = None,
) -> list[dict[str, Any]]:
    """Run dense + lexical search and fuse with RRF."""
    where: dict[str, Any] = {"type": {"$nin": ["header", "footer"]}}
    if document_id:
        where = {"$and": [where, {"document_id": document_id}]}

    dense_hits = dense_search(
        query=query,
        chroma_dir=chroma_dir,
        collection_name=collection_name,
        top_k=top_k * 2,
        where=where,
        embedder=embedder,
    )
    resolved_chunks = chunks_path.resolve()
    lex = _LEXICAL_CACHE.get(resolved_chunks)
    if lex is None:
        lex = LexicalRetriever(resolved_chunks)
        _LEXICAL_CACHE[resolved_chunks] = lex
    lex_hits = lex.search(query=query, top_k=top_k * 2, document_id=document_id)
    return reciprocal_rank_fusion([dense_hits, lex_hits], top_k=top_k)
