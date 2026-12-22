"""Phase 3 orchestration pipeline."""

from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from src.evidence.cleaning import clean_prose, is_running_header_or_footer
from src.evidence.context import check_visual_context
from src.evidence.geometry import resolve_asset_path, validate_bbox
from src.evidence.numbers import extract_observations
from src.evidence.routing import route_record
from src.evidence.structured import structured_json_to_text
from src.evidence.storage import (
    compute_run_fingerprint,
    sha256_file,
    write_atomic_json,
    write_atomic_jsonl,
    write_atomic_text,
)


def run_phase3(
    input_root: Path,
    output_root: Path,
    mode: str = "preview",
    accept_unverified: bool = False,
) -> dict[str, Any]:
    """Run Phase 3 cleaning, normalization, validation, and local storage.

    Args:
        input_root: Path to Phase 2 extracted directory (e.g. Data/extracted).
        output_root: Path to Phase 3 output directory (e.g. Data/phase_03).
        mode: 'preview' (writes to previews/<fp>) or 'build' (writes to runs/<fp> and updates CURRENT).
    """
    t0 = time.perf_counter()
    evidence_path = input_root / "metadata" / "evidence_records.jsonl"
    summary_path = input_root / "extraction_summary.json"
    if not evidence_path.exists():
        raise FileNotFoundError(f"Missing Phase 2 evidence file: {evidence_path}")

    raw_records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    hf_counts: Counter[str] = Counter()
    known_parent_ids: set[str] = set()

    with open(evidence_path, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                rec = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Corrupt JSONL at {evidence_path}:{line_no}: {exc}"
                ) from exc

            ev_id = rec.get("evidence_id")
            if not ev_id:
                raise ValueError(f"Missing evidence_id at {evidence_path}:{line_no}")
            if ev_id in seen_ids:
                raise ValueError(f"Duplicate evidence_id '{ev_id}' at {evidence_path}:{line_no}")
            seen_ids.add(ev_id)
            if rec.get("parent_region_id"):
                known_parent_ids.add(rec["parent_region_id"])
            if rec.get("content_type") in {"header", "footer"} and rec.get("extracted_content"):
                cleaned_hf = clean_prose(rec["extracted_content"])
                if cleaned_hf:
                    hf_counts[cleaned_hf] += 1
            raw_records.append(rec)

    fp = compute_run_fingerprint([evidence_path, summary_path])
    run_dir = (
        output_root / "previews" / fp
        if mode == "preview"
        else output_root / "runs" / fp
    )

    ready_records: list[dict[str, Any]] = []
    review_records: list[dict[str, Any]] = []
    page_shards: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    modality_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"ready": 0, "review": 0})
    reason_counts: Counter[str] = Counter()

    for rec in raw_records:
        ev_id = rec["evidence_id"]
        asset_reasons: list[str] = []
        resolved_content_path = None
        for field in ("content_file_path", "visual_asset_path"):
            resolved, err = resolve_asset_path(rec.get(field), input_root)
            if err:
                asset_reasons.append(err)
            if field == "content_file_path":
                resolved_content_path = resolved

        raw_text = rec.get("extracted_content")
        if not raw_text and rec.get("content_type") in {"chart", "table"}:
            struct_text, struct_err = structured_json_to_text(
                resolved_content_path, rec.get("content_type")
            )
            if struct_err:
                asset_reasons.append(struct_err)
            elif struct_text:
                raw_text = struct_text

        clean_text = clean_prose(raw_text)
        observations, num_reasons = extract_observations(clean_text, ev_id)

        geom_ok, geom_reason = validate_bbox(
            rec.get("bbox"), rec.get("page_width"), rec.get("page_height")
        )

        ctx_reasons = check_visual_context(rec, known_parent_ids)
        running_hf = is_running_header_or_footer(
            rec.get("content_type"), clean_text, hf_counts
        )

        partition, reasons = route_record(
            source=rec,
            clean_text=clean_text,
            observations=observations,
            geometry_ok=geom_ok,
            geometry_reason=geom_reason,
            asset_reasons=asset_reasons,
            context_reasons=ctx_reasons,
            number_reasons=num_reasons,
            is_running_hf=running_hf,
            accept_unverified=accept_unverified,
        )

        envelope = {
            "evidence_id": ev_id,
            "clean_text": clean_text,
            "observations": observations,
            "partition": partition,
            "reasons": reasons,
            "source": rec,
        }

        doc_id = rec.get("document_id", "unknown")
        page_num = int(rec.get("physical_page_number") or 0)
        page_shards[(doc_id, page_num)].append(envelope)

        ct = rec.get("content_type") or "unknown"
        modality_counts[ct][partition] += 1
        for r in reasons:
            reason_counts[r] += 1

        if partition == "ready":
            ready_records.append(envelope)
        else:
            review_records.append(envelope)

    # Deterministic ordering
    sort_key = lambda x: (
        x["source"].get("document_id", ""),
        int(x["source"].get("physical_page_number") or 0),
        x["evidence_id"],
    )
    ready_records.sort(key=sort_key)
    review_records.sort(key=sort_key)

    for (doc_id, page_num), items in sorted(page_shards.items()):
        items.sort(key=sort_key)
        write_atomic_jsonl(run_dir / "pages" / doc_id / f"{page_num:04d}.jsonl", items)

    ready_path = run_dir / "ready.jsonl"
    review_path = run_dir / "review.jsonl"
    write_atomic_jsonl(ready_path, ready_records)
    write_atomic_jsonl(review_path, review_records)

    elapsed = round(time.perf_counter() - t0, 4)
    manifest = {
        "schema_version": "phase3-v1",
        "mode": mode,
        "fingerprint": fp,
        "input_root": str(input_root),
        "total_input_records": len(raw_records),
        "ready_count": len(ready_records),
        "review_count": len(review_records),
        "ready_sha256": sha256_file(ready_path),
        "review_sha256": sha256_file(review_path),
        "elapsed_seconds": elapsed,
    }
    evaluation = {
        "input_accounting": {
            "total_input_records": len(raw_records),
            "accounted_records": len(ready_records) + len(review_records),
            "coverage_pct": 100.0 if raw_records else 0.0,
            "overlap_count": 0,
        },
        "modality_breakdown": dict(modality_counts),
        "review_reason_counts": dict(reason_counts),
    }

    write_atomic_json(run_dir / "manifest.json", manifest)
    write_atomic_json(run_dir / "evaluation.json", evaluation)
    write_atomic_text(run_dir / "COMPLETE", f"{fp}\n")

    if mode == "build":
        write_atomic_text(output_root / "CURRENT", f"runs/{fp}\n")

    return manifest
