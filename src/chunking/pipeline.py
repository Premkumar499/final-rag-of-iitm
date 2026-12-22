"""Phase 4 orchestration pipeline with multimodal content resolution."""

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from src.chunking.content_resolver import resolve_unit_content
from src.chunking.reader import load_ready_units, resolve_phase3_run
from src.chunking.splitters import (
    make_chunk_id,
    split_text_with_spans,
    validate_experiment_config,
)
from src.evidence.storage import (
    sha256_file,
    write_atomic_json,
    write_atomic_jsonl,
    write_atomic_text,
)

SERIALIZER_VERSION = "multimodal-v2"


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
    extracted_root = Path(
        config.get("extracted_root") or p3_manifest.get("input_root") or "Data/extracted"
    )

    cfg_hash = hashlib.sha256(
        (SERIALIZER_VERSION + json.dumps(config, sort_keys=True)).encode("utf-8")
    ).hexdigest()[:12]
    out_run_dir = output_root / "runs" / f"{p3_manifest.get('fingerprint', 'unknown')}_{cfg_hash}"

    exp_summaries: list[dict[str, Any]] = []
    for exp in experiments:
        exp_id = exp["id"]
        strategy = exp["strategy"]
        size = exp["size"]
        overlap = exp.get("overlap", 0)

        chunks: list[dict[str, Any]] = []
        visual_assets: list[dict[str, Any]] = []
        unresolved: list[dict[str, Any]] = []
        outcome_counts: Counter[str] = Counter()
        modality_outcomes: dict[str, Counter[str]] = {}

        for unit in units:
            ev_id = unit["evidence_id"]
            src = unit["source"]
            modality = src.get("content_type") or "text_block"
            modality_outcomes.setdefault(modality, Counter())

            resolved = resolve_unit_content(unit, extracted_root=extracted_root, max_chars=size)
            outcome_counts[resolved.outcome] += 1
            modality_outcomes[modality][resolved.outcome] += 1

            if resolved.outcome == "visual_only" and resolved.visual_record:
                visual_assets.append(resolved.visual_record)
                continue

            if resolved.outcome == "unresolved":
                unresolved.append(
                    {
                        "evidence_id": ev_id,
                        "document_id": src.get("document_id"),
                        "pdf_page": src.get("physical_page_number"),
                        "modality": modality,
                        "reason": resolved.unresolved_reason,
                        "referenced_file": resolved.referenced_file,
                    }
                )
                continue

            for block_idx, block in enumerate(resolved.blocks):
                text = block["text"]
                source_kind = block.get("source_kind", "inline")
                # Structured blocks are already sized to max_chars; inline text uses strategy
                if source_kind != "inline":
                    spans = [(0, len(text), text)]
                else:
                    spans = split_text_with_spans(text, strategy, size, overlap)

                for start, end, sub in spans:
                    if not sub.strip():
                        continue
                    chunk_id = make_chunk_id(
                        exp_id, f"{ev_id}_b{block_idx}", start, end, sub
                    )
                    ref: dict[str, Any] = {
                        "evidence_id": ev_id,
                        "role": "body",
                        "pdf_page": src.get("physical_page_number"),
                        "printed_page": src.get("printed_page_number"),
                        "bbox": src.get("bbox"),
                        "precision": "region",
                        "source_kind": source_kind,
                    }
                    if source_kind == "inline":
                        ref["source_span"] = [start, end]
                        ref["chunk_span"] = [0, len(sub)]
                    if "row_indices" in block:
                        ref["row_indices"] = block["row_indices"]

                    chunks.append(
                        {
                            "chunk_id": chunk_id,
                            "experiment_id": exp_id,
                            "document_id": src.get("document_id"),
                            "source_record_id": ev_id,
                            "modality": modality,
                            "type": modality,
                            "page_number": src.get("physical_page_number"),
                            "bbox": src.get("bbox"),
                            "content_file_path": src.get("content_file_path"),
                            "visual_asset_path": src.get("visual_asset_path"),
                            "extraction_method": src.get("extraction_method"),
                            "verification_status": src.get("verification_status"),
                            "chunking_strategy": strategy,
                            "text": sub,
                            "bbox_space": "pdf_points_top_left",
                            "refs": [ref],
                        }
                    )

        exp_dir = out_run_dir / exp_id
        chunks_path = exp_dir / "chunks.jsonl"
        write_atomic_jsonl(chunks_path, chunks)
        write_atomic_jsonl(exp_dir / "visual_assets.jsonl", visual_assets)
        write_atomic_jsonl(exp_dir / "unresolved.jsonl", unresolved)

        exp_summary = {
            "experiment_id": exp_id,
            "strategy": strategy,
            "size": size,
            "overlap": overlap,
            "chunk_count": len(chunks),
            "visual_only_count": len(visual_assets),
            "unresolved_count": len(unresolved),
            "outcome_counts": dict(outcome_counts),
            "modality_outcomes": {k: dict(v) for k, v in modality_outcomes.items()},
            "chunks_sha256": sha256_file(chunks_path),
        }
        write_atomic_json(exp_dir / "manifest.json", exp_summary)
        exp_summaries.append(exp_summary)

    summary = {
        "schema_version": "phase4-v2",
        "serializer_version": SERIALIZER_VERSION,
        "phase3_fingerprint": p3_manifest.get("fingerprint"),
        "ready_units_count": len(units),
        "experiments": exp_summaries,
        "elapsed_seconds": round(time.perf_counter() - t0, 4),
    }
    write_atomic_json(out_run_dir / "manifest.json", summary)
    write_atomic_text(out_run_dir / "COMPLETE", f"{cfg_hash}\n")
    return summary
