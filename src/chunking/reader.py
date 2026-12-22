"""Pinned Phase 3 input reader for Phase 4."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def resolve_phase3_run(phase3_root: Path, run_dir: Path | None = None) -> Path:
    """Resolve and validate the pinned Phase 3 run directory."""
    if run_dir is None:
        current_file = phase3_root / "CURRENT"
        if not current_file.exists():
            raise FileNotFoundError(f"Phase 3 CURRENT pointer not found: {current_file}")
        rel = current_file.read_text(encoding="utf-8").strip()
        run_dir = phase3_root / rel

    if not (run_dir / "COMPLETE").exists():
        raise ValueError(f"Phase 3 run is incomplete (missing COMPLETE): {run_dir}")
    if not (run_dir / "manifest.json").exists():
        raise ValueError(f"Phase 3 run missing manifest.json: {run_dir}")
    if not (run_dir / "ready.jsonl").exists():
        raise ValueError(f"Phase 3 run missing ready.jsonl: {run_dir}")
    return run_dir


def load_ready_units(run_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load Phase 3 manifest and ready.jsonl records (never review.jsonl)."""
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    units: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    with open(run_dir / "ready.jsonl", "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            rec = json.loads(stripped)
            ev_id = rec.get("evidence_id")
            if not ev_id:
                raise ValueError(f"Missing evidence_id in ready.jsonl:{line_no}")
            if ev_id in seen_ids:
                raise ValueError(f"Duplicate evidence_id '{ev_id}' in ready.jsonl:{line_no}")
            if rec.get("partition") != "ready":
                raise ValueError(f"Non-ready record '{ev_id}' found in ready.jsonl:{line_no}")
            seen_ids.add(ev_id)
            units.append(rec)

    return manifest, units
