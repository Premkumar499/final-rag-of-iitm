"""Embedding wrapper for BAAI/bge-m3."""

from __future__ import annotations

from typing import Sequence


class BGEEmbedder:
    """Dense embedder backed by SentenceTransformer (default: BAAI/bge-m3)."""

    def __init__(self, model_name: str = "BAAI/bge-m3", device: str | None = None) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name, device=device)

    def encode(self, texts: Sequence[str], batch_size: int = 32) -> list[list[float]]:
        """Encode texts into normalized float vectors."""
        if not texts:
            return []
        vecs = self.model.encode(
            list(texts),
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vecs.tolist()
