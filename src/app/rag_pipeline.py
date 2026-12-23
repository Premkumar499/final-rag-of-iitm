"""End-to-end RAG backend pipeline wiring Phases 6, 8, 9, and 10 (Groq)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from langsmith import traceable

from src.app.generator import generate_answer, reformulate_query_from_image
from src.app.image_ocr import extract_image_text_chandra
from src.context.context_builder import build_context
from src.context.query_understanding import analyze_query
from src.indexing.embedder import BGEEmbedder
from src.retrieval.hybrid import hybrid_search
from src.verification.verifier import detect_conflicts, verify_evidence_support

load_dotenv()


def _trace_inputs(inputs: dict[str, Any]) -> dict[str, Any]:
    return {
        "query": inputs.get("query"),
        "top_k": inputs.get("top_k"),
        "has_image": bool(inputs.get("image_bytes")),
        "image_filename": inputs.get("image_filename"),
    }


@traceable(
    name="multimodal_rag.answer_query",
    run_type="chain",
    metadata={
        "agent_id": os.environ.get("LANGSMITH_AGENT_ID", "multimodal-rag"),
        "environment": os.environ.get("LANGSMITH_AGENT_ENVIRONMENT", "production"),
    },
    process_inputs=_trace_inputs,
)
def answer_query(
    query: str,
    chroma_dir: Path = Path("Data/phase_05/chroma/semantic_tfidf"),
    chunks_path: Path = Path("Data/phase_04/runs/fe91c16ccb1eab0a_fa3464e64383/semantic_tfidf/chunks.jsonl"),
    embedder: Any = None,
    top_k: int = 10,
    generator_fn: Callable[[str, str], str] | None = None,
    image_bytes: bytes | None = None,
    image_filename: str = "upload.png",
) -> dict[str, Any]:
    """Run query understanding -> hybrid retrieval -> context -> Groq answer -> verification."""
    image_text = ""
    search_query = query
    if image_bytes:
        image_text = extract_image_text_chandra(image_bytes, filename=image_filename)
        if image_text:
            search_query = reformulate_query_from_image(query, image_text)

    q_info = analyze_query(search_query)
    if embedder is None:
        embedder = BGEEmbedder("qwen/qwen3-embedding-4b")

    sub_queries = q_info.get("sub_queries") or [q_info["clean_query"]]
    per_q_k = max(5, top_k // len(sub_queries)) if len(sub_queries) > 1 else top_k
    per_q_hits = [
        hybrid_search(
            sq,
            chroma_dir=chroma_dir,
            chunks_path=chunks_path,
            top_k=per_q_k,
            embedder=embedder,
            document_id=q_info.get("document_id"),
        )
        for sq in sub_queries
    ]
    seen_cids: set[str] = set()
    hits: list[dict[str, Any]] = []
    for idx in range(per_q_k):
        for q_hits in per_q_hits:
            if idx < len(q_hits):
                h = q_hits[idx]
                if h["chunk_id"] not in seen_cids:
                    seen_cids.add(h["chunk_id"])
                    hits.append(h)
                    if len(hits) >= top_k:
                        break
        if len(hits) >= top_k:
            break

    # Expand with immediately adjacent chunk on the same page to prevent split-paragraph cutoffs
    if hits and chunks_path.exists():
        all_chunks = [json.loads(l) for l in chunks_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        idx_map = {c["chunk_id"]: i for i, c in enumerate(all_chunks)}
        expanded = list(hits)
        for h in hits[:3]:
            i = idx_map.get(h["chunk_id"])
            if i is not None and i + 1 < len(all_chunks):
                nxt = all_chunks[i + 1]
                ref = (nxt.get("refs") or [{}])[0]
                if (
                    nxt["chunk_id"] not in seen_cids
                    and nxt.get("document_id") == (h.get("metadata") or {}).get("document_id")
                    and ref.get("pdf_page") == (h.get("metadata") or {}).get("pdf_page")
                ):
                    seen_cids.add(nxt["chunk_id"])
                    expanded.append(
                        {
                            "chunk_id": nxt["chunk_id"],
                            "text": nxt.get("text") or "",
                            "metadata": {
                                "document_id": nxt.get("document_id", ""),
                                "pdf_page": ref.get("pdf_page", 0),
                                "evidence_id": ref.get("evidence_id", ""),
                                "type": nxt.get("type", ""),
                            },
                            "source": "adjacent",
                        }
                    )
        hits = expanded
    ctx = build_context(hits)
    conflicts = detect_conflicts(hits)

    gen = generator_fn or generate_answer
    full_context = (
        "=== UPLOADED IMAGE CONTENT (USER UPLOAD — COPY VERBATIM, DO NOT ALTER) ===\n"
        f"{image_text}\n"
        "=== END UPLOADED IMAGE CONTENT ===\n\n"
        "=== KNOWLEDGE BASE CHUNKS ===\n"
        f"{ctx['context_text']}"
        if image_text
        else ctx["context_text"]
    )
    answer = gen(query, full_context)
    verification = verify_evidence_support(answer, full_context, ctx["citations"])

    return {
        "query": q_info["clean_query"],
        "answer": answer,
        "citations": ctx["citations"],
        "verification": verification,
        "conflicts": conflicts,
        "image_text": image_text,
    }

