"""CLI for Phase 3 cleaning, normalization, and local evidence storage."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.evidence.pipeline import run_phase3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Phase 3: Cleaning, normalization, and local evidence storage"
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="preview",
        choices=["preview", "build", "evaluate"],
        help="Execution mode (default: preview)",
    )
    parser.add_argument(
        "--input-root",
        type=Path,
        default=Path("Data/extracted"),
        help="Phase 2 extracted directory",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("Data/phase_03"),
        help="Phase 3 output directory",
    )
    parser.add_argument(
        "--accept-unverified",
        action="store_true",
        help="Allow records with verification_status='unverified' into ready if all other checks pass",
    )
    args = parser.parse_args(argv)

    mode = "build" if args.command == "build" else "preview"
    try:
        manifest = run_phase3(
            input_root=args.input_root,
            output_root=args.output_root,
            mode=mode,
            accept_unverified=args.accept_unverified,
        )
    except Exception as exc:
        print(f"Phase 3 failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
