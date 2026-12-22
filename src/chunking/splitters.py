"""Configurable text splitters with exact Unicode span tracking."""

from __future__ import annotations

import hashlib
import re
from typing import Any

SUPPORTED_STRATEGIES = {
    "character",
    "paragraph",
    "sentence",
    "recursive",
    "hierarchical",
    "semantic",
}


def validate_experiment_config(exp: dict[str, Any]) -> None:
    """Validate experiment id, strategy, size, and overlap."""
    strategy = exp.get("strategy")
    if strategy not in SUPPORTED_STRATEGIES:
        raise ValueError(f"Unsupported strategy: {strategy}")
    size = exp.get("size")
    overlap = exp.get("overlap", 0)
    if not isinstance(size, int) or size <= 0:
        raise ValueError(f"Invalid chunk size: {size}")
    if not isinstance(overlap, int) or not (0 <= overlap < size):
        raise ValueError(f"Invalid overlap {overlap} for size {size}")


def split_text_with_spans(
    text: str,
    strategy: str,
    size: int,
    overlap: int = 0,
) -> list[tuple[int, int, str]]:
    """Split text into (start, end, substring) tuples using exact Unicode offsets."""
    if not text:
        return []
    if len(text) <= size:
        return [(0, len(text), text)]

    if strategy == "character":
        spans: list[tuple[int, int, str]] = []
        step = size - overlap
        start = 0
        while start < len(text):
            end = min(start + size, len(text))
            spans.append((start, end, text[start:end]))
            if end == len(text):
                break
            start += step
        return spans

    if strategy == "semantic":
        # Split into sentences and group while adjacent TF-IDF cosine similarity stays above threshold
        sent_spans = split_text_with_spans(text, "sentence", size=size, overlap=0)
        if len(sent_spans) <= 1:
            return sent_spans
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        sents = [s[2] for s in sent_spans]
        vecs = TfidfVectorizer().fit_transform(sents)
        sims = [float(cosine_similarity(vecs[i], vecs[i + 1])[0, 0]) for i in range(len(sents) - 1)]

        spans = []
        cur_start, cur_end, _ = sent_spans[0]
        for i, sim in enumerate(sims):
            next_start, next_end, _ = sent_spans[i + 1]
            if sim >= 0.15 and (next_end - cur_start) <= size:
                cur_end = next_end
            else:
                spans.append((cur_start, cur_end, text[cur_start:cur_end]))
                cur_start, cur_end = next_start, next_end
        spans.append((cur_start, cur_end, text[cur_start:cur_end]))
        return spans

    # Paragraph / sentence / recursive: split on boundaries then pack up to size
    sep_pattern = r"\n\n+" if strategy == "paragraph" else r"(?<=[.!?])\s+|\n+"
    parts: list[tuple[int, int]] = []
    last = 0
    for m in re.finditer(sep_pattern, text):
        if m.start() > last:
            parts.append((last, m.start()))
        last = m.end()
    if last < len(text):
        parts.append((last, len(text)))

    spans = []
    cur_start: int | None = None
    cur_end: int = 0
    for p_start, p_end in parts:
        if cur_start is None:
            cur_start, cur_end = p_start, p_end
        elif p_end - cur_start <= size:
            cur_end = p_end
        else:
            spans.append((cur_start, cur_end, text[cur_start:cur_end]))
            cur_start, cur_end = p_start, p_end
    if cur_start is not None:
        spans.append((cur_start, cur_end, text[cur_start:cur_end]))
    return spans


def make_chunk_id(
    experiment_id: str,
    evidence_id: str,
    start: int,
    end: int,
    text: str,
) -> str:
    """Derive a deterministic chunk ID."""
    h = hashlib.sha256(
        f"{experiment_id}:{evidence_id}:{start}:{end}:{text}".encode("utf-8")
    ).hexdigest()[:16]
    return f"chk_{h}"
