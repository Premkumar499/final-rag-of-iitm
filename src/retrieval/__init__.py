"""Phase 6: Hybrid retrieval (dense ChromaDB + lexical BM25/TF-IDF) and RRF fusion."""

from src.retrieval.hybrid import hybrid_search, reciprocal_rank_fusion

__all__ = ["hybrid_search", "reciprocal_rank_fusion"]
