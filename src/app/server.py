"""FastAPI backend server for the Multimodal RAG React frontend."""

from __future__ import annotations

import base64
import io
import json
import re
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

_PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from src.app.highlighter import render_page_highlights
from src.app.rag_pipeline import answer_query
from src.context.query_understanding import analyze_query
from src.indexing.embedder import BGEEmbedder

DATA_DIR = Path("Data")
CHROMA_DIR = DATA_DIR / "phase_05" / "chroma" / "semantic_tfidf"
CHUNKS_PATH = DATA_DIR / "phase_04" / "runs" / "fe91c16ccb1eab0a_fa3464e64383" / "semantic_tfidf" / "chunks.jsonl"
INVENTORY_PATH = DATA_DIR / "inspection" / "document_inventory.json"

app = FastAPI(
    title="Multimodal RAG API",
    description="FastAPI backend powering the React chat UI for Financial & Government Reports.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@lru_cache(maxsize=1)
def _load_embedder() -> BGEEmbedder:
    return BGEEmbedder("qwen/qwen3-embedding-4b")


@lru_cache(maxsize=1)
def _load_chunk_map() -> dict[str, dict[str, Any]]:
    """Load chunk bbox + normalized text lookup matching Streamlit UI behavior."""
    out: dict[str, dict[str, Any]] = {}
    if CHUNKS_PATH.exists():
        with open(CHUNKS_PATH, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    c = json.loads(line)
                    ref = (c.get("refs") or [{}])[0]
                    norm_text = " ".join((c.get("text") or "").split())
                    out[c["chunk_id"]] = {
                        "bbox": ref.get("bbox"),
                        "text": norm_text,
                        "snippet": norm_text[:280] + ("..." if len(norm_text) > 280 else ""),
                    }
    return out


def _parse_llm_response(raw_ans: str) -> dict[str, Any]:
    """Extract think trace, answer, reasoning, and selected_ranks from raw LLM output."""
    think_matches = re.findall(r"<think>(.*?)</think>", raw_ans, flags=re.DOTALL)
    think_trace = "\n\n".join(m.strip() for m in think_matches if m.strip())

    cleaned = re.sub(r"<think>.*?</think>", "", raw_ans, flags=re.DOTALL).strip()
    cleaned = cleaned.removeprefix("```json").removeprefix("```").removesuffix("```").strip()

    display_ans = raw_ans
    reasoning = ""
    selected_ranks: list[int] = []
    parsed_ok = False

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            display_ans = str(parsed.get("answer", raw_ans))
            reasoning = str(parsed.get("reasoning", "") or "")
            raw_ranks = parsed.get("selected_ranks", [])
            if isinstance(raw_ranks, list):
                selected_ranks = [int(r) for r in raw_ranks if isinstance(r, (int, str)) and str(r).isdigit()]
            parsed_ok = True
    except Exception:
        pass

    return {
        "answer": display_ans,
        "reasoning": reasoning,
        "selected_ranks": selected_ranks,
        "think_trace": think_trace,
        "parsed_json": parsed_ok,
    }


_CALC_LINE_RE = re.compile(
    r"(?:₹|\$|INR|USD)?\s*\d[\d,]*(?:\.\d+)?\s*(?:crore|lakh|million|billion|%|per cent)?\s*"
    r"[+\-×*/÷−]\s*"
    r"(?:₹|\$|INR|USD)?\s*\d[\d,]*(?:\.\d+)?\s*(?:crore|lakh|million|billion|%|per cent)?"
    r"(?:\s*(?:[+\-×*/÷−]\s*(?:₹|\$|INR|USD)?\s*\d[\d,]*(?:\.\d+)?\s*(?:crore|lakh|million|billion|%|per cent)?)*)"
    r"\s*(?:=|≈|equals)\s*"
    r"(?:₹|\$|INR|USD)?\s*\d[\d,]*(?:\.\d+)?\s*(?:crore|lakh|million|billion|%|per cent|percentage points)?",
    re.IGNORECASE,
)

_CALC_KEYWORD_RE = re.compile(
    r"\b(sum|total|combined|difference|change|growth|increase|decrease|percentage|ratio|average|minus|plus|divided|multiplied|calculate|calculation)\b",
    re.IGNORECASE,
)


def _extract_calculations(answer: str, reasoning: str) -> list[dict[str, str]]:
    """Extract explicit arithmetic expressions and calculation sentences for the Flow explainer."""
    steps: list[dict[str, str]] = []
    seen: set[str] = set()

    combined_text = f"{answer}\n{reasoning}"
    for m in _CALC_LINE_RE.finditer(combined_text):
        expr = " ".join(m.group(0).split())
        if expr not in seen:
            seen.add(expr)
            steps.append({"type": "equation", "label": "Arithmetic", "detail": expr})

    # Also capture sentences mentioning calculation keywords with numbers if no equation matched
    if not steps:
        for line in answer.splitlines():
            clean = line.strip(" -*•")
            if not clean or len(clean) < 12:
                continue
            if _CALC_KEYWORD_RE.search(clean) and re.search(r"\d", clean):
                if clean not in seen:
                    seen.add(clean)
                    steps.append({"type": "note", "label": "Calculation Note", "detail": clean})
            if len(steps) >= 5:
                break

    return steps[:8]


def _render_image_to_data_url(pil_image: Any) -> str:
    buf = io.BytesIO()
    pil_image.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    """Return backend readiness, index artifact status, and available PDFs."""
    pdfs = sorted(p.name for p in DATA_DIR.glob("*.pdf")) if DATA_DIR.exists() else []
    chunks_ok = CHUNKS_PATH.exists()
    chroma_ok = CHROMA_DIR.exists()
    inventory_ok = INVENTORY_PATH.exists()
    return {
        "status": "ok",
        "ready_for_rag": chunks_ok and chroma_ok,
        "artifacts": {
            "chunks_jsonl": {"exists": chunks_ok, "path": str(CHUNKS_PATH)},
            "chroma_dir": {"exists": chroma_ok, "path": str(CHROMA_DIR)},
            "document_inventory": {"exists": inventory_ok, "path": str(INVENTORY_PATH)},
        },
        "pdf_count": len(pdfs),
        "pdfs": pdfs,
    }


@app.post("/api/ask")
async def ask_question(
    query: str = Form(...),
    top_k: int = Form(10),
    image: UploadFile | None = File(None),
) -> dict[str, Any]:
    """Run the multimodal RAG pipeline and return answer, highlights, and step-by-step flow."""
    clean_input = query.strip()
    if not clean_input:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    top_k = max(3, min(15, int(top_k)))

    image_bytes: bytes | None = None
    image_filename = "upload.png"
    if image is not None:
        raw = await image.read()
        if raw:
            image_bytes = raw
            image_filename = image.filename or "upload.png"

    if not CHUNKS_PATH.exists() or not CHROMA_DIR.exists():
        raise HTTPException(
            status_code=503,
            detail=(
                "RAG index artifacts are missing in this workspace "
                f"(expected '{CHUNKS_PATH}' and '{CHROMA_DIR}'). "
                "Please run Phases 1–5 indexing first."
            ),
        )

    t0 = time.perf_counter()
    q_info = analyze_query(clean_input)
    t_query_ms = round((time.perf_counter() - t0) * 1000, 1)

    t1 = time.perf_counter()
    try:
        res = answer_query(
            clean_input,
            chroma_dir=CHROMA_DIR,
            chunks_path=CHUNKS_PATH,
            embedder=_load_embedder(),
            top_k=top_k,
            image_bytes=image_bytes,
            image_filename=image_filename,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"RAG pipeline error: {exc}") from exc
    t_rag_ms = round((time.perf_counter() - t1) * 1000, 1)

    parsed = _parse_llm_response(res.get("answer", ""))
    selected_ranks: list[int] = parsed["selected_ranks"]
    display_ans: str = parsed["answer"]
    reasoning: str = parsed["reasoning"]
    think_trace: str = parsed["think_trace"]
    calculations = _extract_calculations(display_ans, reasoning)

    # Enrich citations with snippet and selection status
    chunk_map = _load_chunk_map()
    enriched_citations: list[dict[str, Any]] = []
    for cit in res.get("citations", []):
        info = chunk_map.get(cit["chunk_id"], {})
        enriched_citations.append(
            {
                **cit,
                "selected": cit["rank"] in selected_ranks,
                "has_bbox": bool(info.get("bbox")),
                "snippet": info.get("snippet", ""),
            }
        )

    # Build highlighted source pages (mirrors streamlit_app.py dedup & multi-part logic)
    t2 = time.perf_counter()
    is_multi_part = len(q_info.get("sub_queries", [])) > 1
    highlighted_pages: list[dict[str, Any]] = []
    highlight_errors: list[str] = []

    if selected_ranks:
        dedup_by_text: dict[str, dict[str, Any]] = {}
        for cit in res.get("citations", []):
            info = chunk_map.get(cit["chunk_id"])
            if cit["rank"] in selected_ranks and info and info.get("bbox"):
                dedup_by_text[info["text"]] = cit

        grouped: dict[tuple[str, int], dict[str, list[Any]]] = {}
        for cit in dedup_by_text.values():
            bbox = chunk_map[cit["chunk_id"]]["bbox"]
            key = (cit["document_id"], cit["pdf_page"])
            if key not in grouped:
                grouped[key] = {"bboxes": [], "ranks": [], "ev_ids": []}
            if bbox not in grouped[key]["bboxes"]:
                grouped[key]["bboxes"].append(bbox)
            grouped[key]["ranks"].append(str(cit["rank"]))
            grouped[key]["ev_ids"].append(cit["evidence_id"])

        items_to_render = list(grouped.items())
        if not is_multi_part and len(items_to_render) > 1:
            items_to_render = items_to_render[-1:]

        for (doc_id, page_num), info in items_to_render:
            try:
                img = render_page_highlights(doc_id, page_num, info["bboxes"], data_dir=DATA_DIR)
                highlighted_pages.append(
                    {
                        "document_id": doc_id,
                        "pdf_page": page_num,
                        "ranks": [int(r) for r in info["ranks"]],
                        "evidence_ids": info["ev_ids"],
                        "bbox_count": len(info["bboxes"]),
                        "caption": f"[{', '.join(info['ranks'])}] {doc_id} | p.{page_num} | {', '.join(info['ev_ids'])}",
                        "image_data_url": _render_image_to_data_url(img),
                    }
                )
            except Exception as exc:
                highlight_errors.append(f"{doc_id} p.{page_num}: {exc}")

    t_highlight_ms = round((time.perf_counter() - t2) * 1000, 1)
    total_ms = round((time.perf_counter() - t0) * 1000, 1)

    verification = res.get("verification", {})
    conflicts = res.get("conflicts", [])
    image_text = res.get("image_text", "")

    # Build explicit step-by-step pipeline flow explanation
    flow_steps: list[dict[str, Any]] = [
        {
            "id": "query_understanding",
            "title": "Query Understanding",
            "status": "done",
            "duration_ms": t_query_ms,
            "summary": (
                f"Detected {len(q_info.get('sub_queries', []))} sub-query(s)"
                + (f", doc filter {q_info['document_id']}" if q_info.get("document_id") else "")
                + (f", periods {', '.join(q_info['periods'])}" if q_info.get("periods") else "")
            ),
            "details": {
                "clean_query": q_info.get("clean_query"),
                "sub_queries": q_info.get("sub_queries", []),
                "table_refs": q_info.get("table_refs", []),
                "chart_refs": q_info.get("chart_refs", []),
                "periods": q_info.get("periods", []),
                "document_id": q_info.get("document_id"),
                "is_multi_part": is_multi_part,
            },
        }
    ]

    if image_bytes is not None:
        flow_steps.append(
            {
                "id": "image_ocr",
                "title": "Image OCR (Chandra)",
                "status": "done" if image_text else "warning",
                "summary": (
                    f"Extracted {len(image_text)} characters from '{image_filename}' and reformulated search query."
                    if image_text
                    else f"No text extracted from '{image_filename}'."
                ),
                "details": {
                    "filename": image_filename,
                    "text_length": len(image_text),
                    "mode": "forensic_comparison",
                },
            }
        )

    flow_steps.extend(
        [
            {
                "id": "retrieval_generation",
                "title": "Hybrid Retrieval & Reasoning",
                "status": "done",
                "duration_ms": t_rag_ms,
                "summary": (
                    f"Retrieved top-{top_k} candidates ({len(enriched_citations)} packed into context), "
                    f"selected rank(s) {selected_ranks or 'none'}."
                ),
                "details": {
                    "top_k": top_k,
                    "packed_citations": len(enriched_citations),
                    "selected_ranks": selected_ranks,
                    "parsed_json": parsed["parsed_json"],
                    "has_think_trace": bool(think_trace),
                },
            },
            {
                "id": "calculations",
                "title": "Calculations & Logic Flow",
                "status": "done",
                "summary": (
                    f"Extracted {len(calculations)} explicit calculation step(s) from the reasoning and answer."
                    if calculations
                    else "Direct evidence extraction (no explicit arithmetic equations detected)."
                ),
                "details": {
                    "steps": calculations,
                    "reasoning": reasoning,
                },
            },
            {
                "id": "verification",
                "title": "Evidence Verification & Conflicts",
                "status": "done" if verification.get("verified") else "warning",
                "summary": (
                    f"Decision: {verification.get('decision', 'unknown').upper()} "
                    f"(reason: {verification.get('reason', 'unknown')})"
                    + (f" · {len(conflicts)} potential conflict(s)" if conflicts else "")
                ),
                "details": {
                    "verification": verification,
                    "conflicts": conflicts,
                },
            },
            {
                "id": "highlights",
                "title": "PDF Region Highlighting",
                "status": "done" if highlighted_pages else ("warning" if highlight_errors else "skipped"),
                "duration_ms": t_highlight_ms,
                "summary": (
                    f"Rendered {len(highlighted_pages)} highlighted page(s) "
                    f"(multi-part={is_multi_part})."
                    if highlighted_pages
                    else "No source regions highlighted for this answer."
                ),
                "details": {
                    "page_count": len(highlighted_pages),
                    "is_multi_part": is_multi_part,
                    "errors": highlight_errors,
                },
            },
        ]
    )

    return {
        "query": res.get("query", clean_input),
        "answer": display_ans,
        "reasoning": reasoning,
        "think_trace": think_trace,
        "selected_ranks": selected_ranks,
        "calculations": calculations,
        "citations": enriched_citations,
        "verification": verification,
        "conflicts": conflicts,
        "image_text": image_text,
        "image_filename": image_filename if image_bytes is not None else None,
        "highlighted_pages": highlighted_pages,
        "pipeline_flow": {
            "total_ms": total_ms,
            "is_multi_part": is_multi_part,
            "query_analysis": q_info,
            "steps": flow_steps,
        },
    }
