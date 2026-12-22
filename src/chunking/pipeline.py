"""Phase 4 orchestration pipeline."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from src.chunking.reader import load_ready_units, resolve_phase3_run
from src.chunking.splitters import (
    make_chunk_id,
    split_text_with_spans,
    validate_experiment_config,
)
from src.evidence.storage import sha256_file, write_atomic_json, write_atomic_jsonl, write_atomic_text


def run_phase4(
    config: dict[str, Any],
    phase3_run_dir: Path | None = None,
) -> dict[str, Any]:
    """Run all configured Phase 4 chunking experiments on a frozen Phase 3 snapshot."""
    t0 = time.perf_counter()
    phase3_root = Path(config.get("phase3_root", "Data/phase_03"))
    output_root = Path(config.get("output_root", "Data/phase_04"))
    experiments = config.get("experiments", [])

    seen_exp_ids: set[str] = set()
    for exp in experiments:
        exp_id = exp.get("id")
        if not exp_id or exp_id in seen_exp_ids:
            raise ValueError(f"Duplicate or missing experiment id: {exp_id}")
        seen_exp_ids.add(exp_id)
        validate_experiment_config(exp)

    run_dir = resolve_phase3_run(phase3_root, phase3_run_dir)
    p3_manifest, units = load_ready_units(run_dir)

    cfg_hash = hashlib.sha256(
        json.dumps(config, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    out_run_dir = output_root / "runs" / f"{p3_manifest.get('fingerprint', 'unknown')}_{cfg_hash}"

    exp_summaries: list[dict[str, Any]] = []
    for exp in experiments:
        exp_id = exp["id"]
        strategy = exp["strategy"]
        size = exp["size"]
        overlap = exp.get("overlap", 0)

        chunks: list[dict[str, Any]] = []
        for unit in units:
            ev_id = unit["evidence_id"]
            src = unit["source"]
            text = unit.get("clean_text") or ""
            if strategy == "hierarchical":
                parent_size = exp.get("parent_size", size * 3)
                parent_spans = split_text_with_spans(text, "character", parent_size, 0)
                for p_start, p_end, p_sub in parent_spans:
                    parent_id = make_chunk_id(f"{exp_id}_parent", ev_id, p_start, p_end, p_sub)
                    child_spans = split_text_with_spans(p_sub, "character", size, overlap)
                    for c_start, c_end, c_sub in child_spans:
                        abs_start, abs_end = p_start + c_start, p_start + c_end
                        chunk_id = make_chunk_id(exp_id, ev_id, abs_start, abs_end, c_sub)
                        chunks.append(
                            {
                                "chunk_id": chunk_id,
                                "parent_id": parent_id,
                                "experiment_id": exp_id,
                                "document_id": src.get("document_id"),
                                "type": src.get("content_type", "text_block"),
                                "text": c_sub,
                                "bbox_space": "pdf_points_top_left",
                                "refs": [
                                    {
                                        "evidence_id": ev_id,
                                        "role": "body",
                                        "pdf_page": src.get("physical_page_number"),
                                        "printed_page": src.get("printed_page_number"),
                                        "bbox": src.get("bbox"),
                                        "precision": "region",
                                        "source_span": [abs_start, abs_end],
                                        "chunk_span": [0, len(c_sub)],
                                    }
                                ],
                            }
                        )
                continue

            spans = split_text_with_spans(text, strategy, size, overlap)

            for start, end, sub in spans:
                chunk_id = make_chunk_id(exp_id, ev_id, start, end, sub)
                chunks.append(
                    {
                        "chunk_id": chunk_id,
                        "experiment_id": exp_id,
                        "document_id": src.get("document_id"),
                        "type": src.get("content_type", "text_block"),
                        "text": sub,
                        "bbox_space": "pdf_points_top_left",
                        "refs": [
                            {
                                "evidence_id": ev_id,
                                "role": "body",
                                "pdf_page": src.get("physical_page_number"),
                                "printed_page": src.get("printed_page_number"),
                                "bbox": src.get("bbox"),
                                "precision": "region",
                                "source_span": [start, end],
                                "chunk_span": [0, len(sub)],
                            }
                        ],
                    }
                )

        exp_dir = out_run_dir / exp_id
        chunks_path = exp_dir / "chunks.jsonl"
        write_atomic_jsonl(chunks_path, chunks)
        exp_summary = {
            "experiment_id": exp_id,
            "strategy": strategy,
            "size": size,
            "overlap": overlap,
            "chunk_count": len(chunks),
            "chunks_sha256": sha256_file(chunks_path),
        }
        write_atomic_json(exp_dir / "manifest.json", exp_summary)
        exp_summaries.append(exp_summary)

    summary = {
        "schema_version": "phase4-v1",
        "phase3_fingerprint": p3_manifest.get("fingerprint"),
        "ready_units_count": len(units),
        "experiments": exp_summaries,
        "elapsed_seconds": round(time.perf_counter() - t0, 4),
    }
    write_atomic_json(out_run_dir / "manifest.json", summary)
    write_atomic_text(out_run_dir / "COMPLETE", f"{cfg_hash}\n")
    return summary
