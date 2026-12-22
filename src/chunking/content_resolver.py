"""Modality-aware content resolution layer for Phase 4."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.chunking.serializers.chart_serializer import serialize_chart
from src.chunking.serializers.table_serializer import serialize_table
from src.chunking.serializers.visual_serializer import build_visual_only_record


@dataclass
class ResolvedUnit:
    """Outcome of resolving a Phase 3 ready record into chunkable or visual evidence."""

    outcome: str  # "text_chunkable" | "visual_only" | "unresolved"
    blocks: list[dict[str, Any]] = field(default_factory=list)
    visual_record: dict[str, Any] | None = None
    unresolved_reason: str | None = None
    referenced_file: str | None = None


def _resolve_path(raw_path: str | None, extracted_root: Path) -> Path | None:
    if not raw_path:
        return None
    rel = raw_path.replace("\\", "/").lstrip("/")
    for prefix in ("data/extracted/", "Data/extracted/"):
        if rel.startswith(prefix):
            rel = rel[len(prefix) :]
            break
    candidate = (extracted_root / rel).resolve()
    try:
        candidate.relative_to(extracted_root.resolve())
    except ValueError:
        return None
    return candidate


def resolve_unit_content(
    unit: dict[str, Any],
    extracted_root: Path,
    max_chars: int = 1200,
) -> ResolvedUnit:
    """Resolve inline clean_text and/or external structured JSON/visual assets."""
    src = unit["source"]
    modality = src.get("content_type") or "text_block"
    clean_text = (unit.get("clean_text") or "").strip()
    cp = src.get("content_file_path")
    vp = src.get("visual_asset_path")

    if modality in {"table", "chart"} and cp:
        resolved_cp = _resolve_path(cp, extracted_root)
        if resolved_cp is None or not resolved_cp.exists():
            return ResolvedUnit(
                outcome="unresolved",
                unresolved_reason="missing_content_file",
                referenced_file=cp,
            )
        try:
            data = json.loads(resolved_cp.read_text(encoding="utf-8"))
        except Exception:
            return ResolvedUnit(
                outcome="unresolved",
                unresolved_reason="invalid_structured_json",
                referenced_file=cp,
            )

        blocks = (
            serialize_table(data, max_chars=max_chars)
            if modality == "table"
            else serialize_chart(data, max_chars=max_chars)
        )
        for b in blocks:
            b["source_kind"] = f"{modality}_json"

        # If inline clean_text exists and isn't already represented, keep it if non-redundant
        if clean_text and not any(clean_text in b["text"] for b in blocks):
            blocks.insert(0, {"text": clean_text, "source_kind": "inline"})

        if not blocks:
            return ResolvedUnit(
                outcome="unresolved",
                unresolved_reason="empty_structured_content",
                referenced_file=cp,
            )
        return ResolvedUnit(outcome="text_chunkable", blocks=blocks)

    if clean_text:
        return ResolvedUnit(
            outcome="text_chunkable",
            blocks=[{"text": clean_text, "source_kind": "inline"}],
        )

    if vp:
        resolved_vp = _resolve_path(vp, extracted_root)
        if resolved_vp is None or not resolved_vp.exists():
            return ResolvedUnit(
                outcome="unresolved",
                unresolved_reason="missing_visual_asset",
                referenced_file=vp,
            )
        return ResolvedUnit(
            outcome="visual_only",
            visual_record=build_visual_only_record(unit, str(resolved_vp)),
        )

    return ResolvedUnit(
        outcome="unresolved",
        unresolved_reason="empty_or_insufficient_evidence",
    )
