"""CLI for Phase 6 hybrid retrieval."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.retrieval.dense import dense_search
from src.retrieval.hybrid import hybrid_search
from src.retrieval.lexical import LexicalRetriever


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 6: Retrieval & RRF")
    parser.add_argument("query", type=str, help="Search query")
    parser.add_argument(
        "--mode",
        choices=["hybrid", "dense", "lexical"],
        default="hybrid",
        help="Retrieval mode (default: hybrid)",
    )
    parser.add_argument(
        "--chroma-dir",
        type=Path,
        default=Path("Data/phase_05/chroma/semantic_tfidf"),
    )
    parser.add_argument(
        "--chunks-path",
        type=Path,
        default=Path("Data/phase_04/runs/fe91c16ccb1eab0a_5f08579bcd0e/semantic_tfidf/chunks.jsonl"),
    )
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args(argv)

    if args.mode == "dense":
        results = dense_search(args.query, args.chroma_dir, top_k=args.top_k)
    elif args.mode == "lexical":
        results = LexicalRetriever(args.chunks_path).search(args.query, top_k=args.top_k)
    else:
        results = hybrid_search(
            args.query,
            chroma_dir=args.chroma_dir,
            chunks_path=args.chunks_path,
            top_k=args.top_k,
        )

    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
