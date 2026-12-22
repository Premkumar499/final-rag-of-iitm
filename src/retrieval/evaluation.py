"""Retrieval accuracy evaluation metrics (Precision@K, Recall@K, HitRate@K, MRR, MAP@K, NDCG@K)."""

from __future__ import annotations

import math
from typing import Any


def _is_relevant(hit: dict[str, Any], expected: dict[str, Any]) -> bool:
    """Check if a retrieved chunk matches the expected document_id and pdf_page."""
    meta = hit.get("metadata") or {}
    if meta.get("document_id") != expected.get("document_id"):
        return False
    if "pdf_page" in expected and meta.get("pdf_page") != expected["pdf_page"]:
        return False
    return True


def score_single_query(
    results: list[dict[str, Any]],
    expected: dict[str, Any],
    k: int = 5,
    total_relevant: int = 1,
) -> dict[str, float]:
    """Compute all 6 binary-relevance metrics for a single query at cutoff k."""
    top_k = results[:k]
    rels = [1 if _is_relevant(r, expected) else 0 for r in top_k]
    tp = sum(rels)

    if tp == 0:
        return {
            f"Precision@{k}": 0.0,
            f"Recall@{k}": 0.0,
            f"HitRate@{k}": 0.0,
            "MRR": 0.0,
            f"MAP@{k}": 0.0,
            f"NDCG@{k}": 0.0,
        }

    eff_total_rel = max(total_relevant, tp)
    precision = tp / k
    recall = min(1.0, tp / eff_total_rel)
    hit_rate = 1.0

    rr = 0.0
    for idx, rel in enumerate(rels, start=1):
        if rel:
            rr = 1.0 / idx
            break

    ap_sum = 0.0
    rel_so_far = 0
    for idx, rel in enumerate(rels, start=1):
        if rel:
            rel_so_far += 1
            ap_sum += rel_so_far / idx
    map_k = ap_sum / min(eff_total_rel, k)

    dcg = sum(rel / math.log2(idx + 1) for idx, rel in enumerate(rels, start=1))
    ideal_rels = [1] * min(eff_total_rel, k)
    idcg = sum(rel / math.log2(idx + 1) for idx, rel in enumerate(ideal_rels, start=1))
    ndcg = dcg / idcg if idcg > 0 else 0.0

    return {
        f"Precision@{k}": round(precision, 4),
        f"Recall@{k}": round(recall, 4),
        f"HitRate@{k}": round(hit_rate, 4),
        "MRR": round(rr, 4),
        f"MAP@{k}": round(map_k, 4),
        f"NDCG@{k}": round(ndcg, 4),
    }


def evaluate_retrieval(
    queries: list[dict[str, Any]],
    search_fn: Any,
    k: int = 5,
) -> dict[str, Any]:
    """Compute aggregate metrics (excluding unresolved queries) and per-query breakdown."""
    if not queries:
        return {"aggregate": {}, "denominator": 0, "per_query": [], "unresolved_cases": []}

    per_query: list[dict[str, Any]] = []
    unresolved_cases: list[dict[str, Any]] = []
    metric_keys = [f"Precision@{k}", f"Recall@{k}", f"HitRate@{k}", "MRR", f"MAP@{k}", f"NDCG@{k}"]
    sums = {m: 0.0 for m in metric_keys}
    scored_count = 0

    for q in queries:
        if q.get("status") == "unresolved":
            unresolved_cases.append(
                {
                    "query": q["query"],
                    "expected": q.get("expected"),
                    "status": "unresolved",
                    "reason": q.get("reason", "unresolved_ground_truth"),
                    "audit_evidence": q.get("audit_evidence"),
                }
            )
            continue

        scored_count += 1
        results = search_fn(q["query"], k)
        q_scores = score_single_query(
            results,
            q["expected"],
            k=k,
            total_relevant=q.get("total_relevant", 1),
        )
        for m in metric_keys:
            sums[m] += q_scores[m]

        per_query.append(
            {
                "query": q["query"],
                "expected": q["expected"],
                "top_k": [
                    {
                        "chunk_id": r["chunk_id"],
                        "document_id": (r.get("metadata") or {}).get("document_id"),
                        "pdf_page": (r.get("metadata") or {}).get("pdf_page"),
                    }
                    for r in results[:k]
                ],
                "scores": q_scores,
            }
        )

    aggregate = (
        {m: round(sums[m] / scored_count, 4) for m in metric_keys}
        if scored_count > 0
        else {}
    )
    return {
        "aggregate": aggregate,
        "denominator": scored_count,
        "total_queries": len(queries),
        "unresolved_count": len(unresolved_cases),
        "per_query": per_query,
        "unresolved_cases": unresolved_cases,
    }
