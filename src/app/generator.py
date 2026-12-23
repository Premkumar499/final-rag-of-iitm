"""Groq API answer generator with automatic model/provider fallback for Phase 10."""

from __future__ import annotations

import os
import time
import requests
from dotenv import load_dotenv
from langsmith import traceable

load_dotenv()

_FALLBACK_GROQ_MODELS = ("openai/gpt-oss-20b",)
_OPENROUTER_FALLBACK_MODEL = "qwen/qwen3-32b"


def _chat_completion(
    url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    timeout: int,
) -> requests.Response:
    return requests.post(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "temperature": temperature,
            "messages": messages,
        },
        timeout=timeout,
    )


def _call_with_fallback(
    messages: list[dict[str, str]],
    *,
    model: str,
    temperature: float,
    timeout: int,
    api_key: str | None = None,
) -> str:
    """Call Groq with automatic fallback to alternate Groq model and OpenRouter on 429."""
    groq_key = api_key or os.environ.get("GROQ_API_KEY")
    openrouter_key = os.environ.get("OPENROUTER_API_KEY")
    if not groq_key and not openrouter_key:
        raise ValueError("GROQ_API_KEY is not set")

    last_resp: requests.Response | None = None
    if groq_key:
        candidates = [model] + [m for m in _FALLBACK_GROQ_MODELS if m != model]
        for cand in candidates:
            resp = _chat_completion(
                "https://api.groq.com/openai/v1/chat/completions",
                groq_key,
                cand,
                messages,
                temperature=temperature,
                timeout=timeout,
            )
            if resp.status_code == 200:
                content = (resp.json()["choices"][0]["message"].get("content") or "").strip()
                if content:
                    return content
                last_resp = resp
                continue
            if resp.status_code in (429, 404):
                last_resp = resp
                continue
            resp.raise_for_status()

    if openrouter_key:
        resp = _chat_completion(
            "https://openrouter.ai/api/v1/chat/completions",
            openrouter_key,
            _OPENROUTER_FALLBACK_MODEL,
            messages,
            temperature=temperature,
            timeout=timeout,
        )
        if resp.status_code == 200:
            content = (resp.json()["choices"][0]["message"].get("content") or "").strip()
            if content:
                return content
        last_resp = resp

    if last_resp is not None:
        last_resp.raise_for_status()
    raise RuntimeError("No LLM provider succeeded")


@traceable(
    name="groq.generate_answer",
    run_type="llm",
    process_inputs=lambda d: {"query": d.get("query"), "model": d.get("model"), "context_chars": len(d.get("context_text") or "")},
)
def generate_answer(
    query: str,
    context_text: str,
    model: str = "qwen/qwen3.8-27b",
    api_key: str | None = None,
) -> str:
    """Generate a citation-grounded answer using Groq (falling back cleanly on 429)."""
    is_image_compare = "=== UPLOADED IMAGE CONTENT" in context_text
    if is_image_compare:
        system_prompt = (
            "You are a forensic document auditor comparing a USER-UPLOADED IMAGE against KNOWLEDGE BASE diagrams/chunks [1]..[N].\n"
            "STRICT RULES:\n"
            "1. Keep the two sources strictly separated. NEVER copy, alter, or substitute words, form numbers (e.g., Form-3 vs Form-4), or quoted labels (e.g., 'Original' vs 'Revised') from the Knowledge Base into the Uploaded Image column or vice versa.\n"
            "2. Select the chunk(s) in [1]..[N] that represent the EXACT SAME diagram/table/heading as the uploaded image (matching title and item structure verbatim). Do NOT pick a different summary chart just because it has percentages.\n"
            "3. In \"answer\", output:\n"
            "   - A concise 1-2 sentence verdict listing every exact discrepancy.\n"
            "   - A Markdown comparison table with columns: `| Field / Item | Uploaded Image | Knowledge Base [rank] | Status |` showing EVERY line verbatim (Mark each row `Match` or `DIFFERENCE`).\n"
            "4. Cite the matching KB chunk inline as [rank], and put ONLY the exact matching chunk rank(s) in \"selected_ranks\".\n"
            "Respond ONLY with valid JSON (no markdown fences) with keys: \"selected_ranks\" (list of ints), \"reasoning\" (brief string), \"answer\" (markdown string)."
        )
    else:
        system_prompt = (
            "You are an expert financial and government-report analyst.\n"
            "You will be given a Question and the Top-10 retrieved evidence chunks [1]..[10].\n"
            "Follow this exact reasoning process:\n"
            "1. Evaluate each chunk [1]..[10] for relevance to the exact entity, metric, period, and document.\n"
            "2. Select ONLY the chunk(s) that directly support the answer.\n"
            "3. Answer the question using ONLY facts from the selected chunk(s), preserving exact numbers, units, and currency, and citing them inline as [1], [2], etc.\n"
            "4. For combined/sum/difference/multi-part questions, extract each component from its supporting chunk, show the exact arithmetic, and include all supporting chunks in selected_ranks.\n"
            "5. When asked for a report title, return the full official title rather than a short parenthetical label.\n"
            "6. If none of the chunks contain the answer, state clearly that the provided context does not contain the answer.\n"
            "Respond in JSON with keys: \"selected_ranks\" (list of ints), \"reasoning\" (brief string), \"answer\" (string)."
        )
    return _call_with_fallback(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Context:\n{context_text}\n\nQuestion: {query}"},
        ],
        model=model,
        temperature=0.1,
        timeout=60,
        api_key=api_key,
    )


@traceable(
    name="groq.reformulate_query_from_image",
    run_type="llm",
    process_inputs=lambda d: {"user_query": d.get("user_query"), "model": d.get("model"), "image_text_chars": len(d.get("image_text") or "")},
)
def reformulate_query_from_image(
    user_query: str,
    image_text: str,
    model: str = "qwen/qwen3.8-27b",
    api_key: str | None = None,
) -> str:
    """Generate a focused search query combining user_query and OCR-extracted image_text.

    Falls back to alternate models/providers on 429, and finally to concatenated
    query + OCR text if all LLM endpoints fail.
    """
    try:
        return _call_with_fallback(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Convert the user's question and extracted image text into a single concise "
                        "search query (keywords, document/table/chart names, years, metrics) to "
                        "retrieve matching facts from the knowledge base. Return ONLY the search query."
                    ),
                },
                {
                    "role": "user",
                    "content": f"User Question: {user_query}\n\nExtracted Image Text:\n{image_text[:2000]}",
                },
            ],
            model=model,
            temperature=0.0,
            timeout=30,
            api_key=api_key,
        )
    except Exception:
        compact_ocr = " ".join(image_text.split())[:400]
        return f"{user_query} {compact_ocr}".strip()
