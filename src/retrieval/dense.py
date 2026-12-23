"""Dense retrieval against ChromaDB using BAAI/bge-m3."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb
from langsmith import traceable

from src.indexing.embedder import BGEEmbedder


@traceable(
    name="retrieval.dense_search",
    run_type="retriever",
    process_inputs=lambda d: {
        "query": d.get("query"),
        "collection_name": d.get("collection_name"),
        "top_k": d.get("top_k"),
        "where": d.get("where"),
    },
)
def dense_search(
    query: str,
    chroma_dir: Path,
    collection_name: str = "semantic_tfidf",
    top_k: int = 10,
    where: dict[str, Any] | None = None,
    embedder: BGEEmbedder | None = None,
) -> list[dict[str, Any]]:
    """Query ChromaDB collection with a dense BAAI/bge-m3 query embedding."""
    if embedder is None:
        embedder = BGEEmbedder(model_name="BAAI/bge-m3")
    q_vec = embedder.encode([query])[0]

    client = chromadb.PersistentClient(path=str(chroma_dir))
    col = client.get_collection(collection_name)
    effective_where = where if where is not None else {"type": {"$nin": ["header", "footer"]}}
    res = col.query(
        query_embeddings=[q_vec],
        n_results=top_k,
        where=effective_where,
        include=["documents", "metadatas", "distances"],
    )

    hits: list[dict[str, Any]] = []
    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]

    for cid, doc, meta, dist in zip(ids, docs, metas, dists):
        hits.append(
            {
                "chunk_id": cid,
                "score": round(1.0 - float(dist), 6),
                "text": doc,
                "metadata": meta,
                "source": "dense",
            }
        )
    return hits
