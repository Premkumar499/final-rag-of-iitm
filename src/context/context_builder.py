"""Citation-preserving context window assembly."""

from __future__ import annotations

from typing import Any

from langsmith import traceable


@traceable(name="context.build_context", run_type="chain")
def build_context(
    hits: list[dict[str, Any]],
    max_chars: int = 8000,
) -> dict[str, Any]:
    """Deduplicate retrieved chunks and pack them into a citation-tagged context string."""
    seen_ids: set[str] = set()
    blocks: list[str] = []
    citations: list[dict[str, Any]] = []
    total_chars = 0

    for rank, hit in enumerate(hits, start=1):
        cid = hit.get("chunk_id")
        if not cid or cid in seen_ids:
            continue
        seen_ids.add(cid)

        meta = hit.get("metadata") or {}
        doc_id = meta.get("document_id", "unknown")
        page = meta.get("pdf_page", 0)
        ev_id = meta.get("evidence_id", "")
        text = (hit.get("text") or "").strip()
        if not text:
            continue

        header = f"[{rank}] ({doc_id} | p.{page} | {ev_id})"
        block = f"{header}\n{text}"
        if total_chars + len(block) > max_chars and blocks:
            break

        blocks.append(block)
        total_chars += len(block) + 2
        citations.append(
            {
                "rank": rank,
                "chunk_id": cid,
                "evidence_id": ev_id,
                "document_id": doc_id,
                "pdf_page": page,
            }
        )

    return {
        "context_text": "\n\n".join(blocks),
        "citations": citations,
        "used_chunks": len(citations),
        "total_chars": len("\n\n".join(blocks)),
    }
