"""Streamlit prototype UI for Multimodal RAG with PDF region highlights."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import streamlit as st

from src.app.highlighter import render_page_highlights
from src.app.rag_pipeline import answer_query
from src.indexing.embedder import BGEEmbedder

st.set_page_config(page_title="Multimodal RAG", layout="wide")
st.title("Multimodal RAG — Financial & Government Reports")

CHUNKS_PATH = Path("Data/phase_04/runs/fe91c16ccb1eab0a_fa3464e64383/semantic_tfidf/chunks.jsonl")


@st.cache_resource
def _load_embedder() -> BGEEmbedder:
    return BGEEmbedder("qwen/qwen3-embedding-4b")


@st.cache_data
def _load_chunk_map() -> dict[str, dict]:
    out: dict[str, dict] = {}
    if CHUNKS_PATH.exists():
        with open(CHUNKS_PATH, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    c = json.loads(line)
                    ref = (c.get("refs") or [{}])[0]
                    if ref.get("bbox"):
                        out[c["chunk_id"]] = {"bbox": ref["bbox"], "text": " ".join((c.get("text") or "").split())}
    return out


with st.sidebar:
    st.header("Settings")
    top_k = st.slider("Top-K", min_value=3, max_value=15, value=10)

query = st.text_input(
    "Ask a question:",
    placeholder="e.g., According to Chart IV.13 of the Economic Survey 2024-25, what was the all-India tomato production in 2023-24?",
)
uploaded_image = st.file_uploader("Upload an image to compare (optional)", type=["png", "jpg", "jpeg"])

if st.button("Ask", type="primary") and query.strip():
    with st.spinner("Searching & reasoning..."):
        res = answer_query(
            query,
            embedder=_load_embedder(),
            top_k=top_k,
            image_bytes=uploaded_image.getvalue() if uploaded_image else None,
            image_filename=uploaded_image.name if uploaded_image else "upload.png",
        )

    raw_ans = res["answer"]
    selected_ranks: list[int] = []
    display_ans = raw_ans
    reasoning = ""
    try:
        import re as _re
        cleaned = _re.sub(r"<think>.*?</think>", "", raw_ans, flags=_re.DOTALL).strip()
        cleaned = cleaned.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(cleaned)
        display_ans = parsed.get("answer", raw_ans)
        reasoning = parsed.get("reasoning", "")
        selected_ranks = parsed.get("selected_ranks", [])
    except Exception:
        pass

    col1, col2 = st.columns([1, 1])
    with col1:
        st.subheader("Answer")
        st.markdown(display_ans)
        if reasoning:
            st.caption(f"Reasoning: {reasoning}")
        if res.get("image_text"):
            with st.expander("Extracted text from uploaded image (Chandra OCR)", expanded=False):
                st.code(res["image_text"])

    with col2:
        st.subheader("Highlighted Source Pages")
        chunk_map = _load_chunk_map()
        ranks_to_show = selected_ranks if selected_ranks else []
        if not ranks_to_show:
            st.info("No matching source region to highlight.")
        # If two selected chunks have exact same text, keep the last one
        dedup_by_text: dict[str, dict] = {}
        for cit in res["citations"]:
            if cit["rank"] in ranks_to_show and cit["chunk_id"] in chunk_map:
                norm_text = chunk_map[cit["chunk_id"]]["text"]
                dedup_by_text[norm_text] = cit

        grouped: dict[tuple[str, int], dict[str, list]] = {}
        for cit in dedup_by_text.values():
            bbox = chunk_map[cit["chunk_id"]]["bbox"]
            key = (cit["document_id"], cit["pdf_page"])
            if key not in grouped:
                grouped[key] = {"bboxes": [], "ranks": [], "ev_ids": []}
            if bbox not in grouped[key]["bboxes"]:
                grouped[key]["bboxes"].append(bbox)
            grouped[key]["ranks"].append(str(cit["rank"]))
            grouped[key]["ev_ids"].append(cit["evidence_id"])
        from src.context.query_understanding import analyze_query
        is_multi_part = len(analyze_query(query).get("sub_queries", [])) > 1
        items_to_render = list(grouped.items())
        if not is_multi_part and len(items_to_render) > 1:
            items_to_render = items_to_render[-1:]
        for (doc_id, page_num), info in items_to_render:
            img = render_page_highlights(doc_id, page_num, info["bboxes"])
            st.image(img, caption=f"[{', '.join(info['ranks'])}] {doc_id} | p.{page_num} | {', '.join(info['ev_ids'])}")
