"""Groq API answer generator for Phase 10."""

from __future__ import annotations

import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()


def generate_answer(
    query: str,
    context_text: str,
    model: str = "qwen/qwen3.8-27b",
    api_key: str | None = None,
) -> str:
    """Generate a citation-grounded answer using Groq Chat Completions API."""
    key = api_key or os.environ.get("GROQ_API_KEY")
    if not key:
        raise ValueError("GROQ_API_KEY is not set")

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
    for attempt in range(5):
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": f"Context:\n{context_text}\n\nQuestion: {query}",
                    },
                ],
            },
            timeout=60,
        )
        if resp.status_code == 429 and attempt < 4:
            time.sleep(3 * (attempt + 1))
            continue
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()
    raise RuntimeError("Groq API rate limit exceeded")
