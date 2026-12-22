"""CLI for Phase 5: Embed Phase 4 chunks and store in separate ChromaDBs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.indexing.pipeline import run_phase5


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 5: Embedding & ChromaDB Indexing")
    parser.add_argument(
        "--phase4-run",
        type=Path,
        required=True,
        help="Path to Phase 4 run directory",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("Data/phase_05"),
        help="Path to Phase 5 output directory",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="BAAI/bge-m3",
        help="Embedding model name (default: BAAI/bge-m3)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=32,
        help="Embedding batch size",
    )
    args = parser.parse_args(argv)

    try:
        manifest = run_phase5(
            phase4_run_dir=args.phase4_run,
            output_root=args.output_root,
            model_name=args.model,
            batch_size=args.batch_size,
        )
    except Exception as exc:
        print(f"Phase 5 failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
