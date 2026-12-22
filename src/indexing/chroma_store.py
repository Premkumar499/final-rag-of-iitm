"""Separate ChromaDB vector store per Phase 4 experiment."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb


def index_chunks_to_chroma(
    chroma_dir: Path,
    collection_name: str,
    chunks: list[dict[str, Any]],
    embeddings: list[list[float]],
    batch_size: int = 500,
) -> int:
    """Create/update a ChromaDB PersistentClient collection for one experiment."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    total = len(chunks)
    for i in range(0, total, batch_size):
        batch_chunks = chunks[i : i + batch_size]
        batch_embs = embeddings[i : i + batch_size]
        ids = [c["chunk_id"] for c in batch_chunks]
        docs = [c.get("text") or "" for c in batch_chunks]
        metas = []
        for c in batch_chunks:
            ref = (c.get("refs") or [{}])[0]
            metas.append(
                {
                    "experiment_id": str(c.get("experiment_id") or ""),
                    "document_id": str(c.get("document_id") or ""),
                    "type": str(c.get("type") or ""),
                    "evidence_id": str(ref.get("evidence_id") or ""),
                    "pdf_page": int(ref.get("pdf_page") or 0),
                    "parent_id": str(c.get("parent_id") or ""),
                }
            )
        collection.upsert(
            ids=ids,
            embeddings=batch_embs,
            documents=docs,
            metadatas=metas,
        )
    return collection.count()
