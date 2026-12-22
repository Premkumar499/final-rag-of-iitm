"""CLI for Phase 4 configurable chunking experiments."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.chunking.pipeline import run_phase4


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 4: Configurable chunking experiments")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/chunking.json"),
        help="Path to chunking configuration JSON",
    )
    parser.add_argument(
        "--phase3-run",
        type=Path,
        default=None,
        help="Optional explicit Phase 3 run/preview directory",
    )
    args = parser.parse_args(argv)

    config = json.loads(args.config.read_text(encoding="utf-8"))
    try:
        summary = run_phase4(config, phase3_run_dir=args.phase3_run)
    except Exception as exc:
        print(f"Phase 4 failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
