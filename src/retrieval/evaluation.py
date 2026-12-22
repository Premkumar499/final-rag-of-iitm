"""Retrieval accuracy evaluation metrics (Precision@K, Recall@K, HitRate@K, MRR, MAP@K, NDCG@K)."""

from __future__ import annotations

import math
from typing import Any


def _iter_targets(expected: dict[str, Any] | list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize expected qrel specification into a list of target dicts."""
    if isinstance(expected, list):
        return [t for t in expected if isinstance(t, dict)]
    if isinstance(expected, dict) and isinstance(expected.get("targets"), list):
        return [t for t in expected["targets"] if isinstance(t, dict)]
    if isinstance(expected, dict):
        return [expected]
    return []


def _matches_target(hit: dict[str, Any], target: dict[str, Any]) -> bool:
    """Check whether a retrieved chunk matches a single qrel target."""
    meta = hit.get("metadata") or {}
    if target.get("document_id") and meta.get("document_id") != target["document_id"]:
        return False
    if "pdf_page" in target and target["pdf_page"] is not None and meta.get("pdf_page") != target["pdf_page"]:
        return False
    if target.get("evidence_ids"):
        ev_id = meta.get("evidence_id") or ""
        if ev_id not in set(target["evidence_ids"]):
            return False
    return True


def _is_relevant(hit: dict[str, Any], expected: dict[str, Any] | list[dict[str, Any]]) -> bool:
    """Check if a retrieved chunk matches any independently defined qrel target."""
    targets = _iter_targets(expected)
    return any(_matches_target(hit, t) for t in targets)


def score_single_query(
    results: list[dict[str, Any]],
    expected: dict[str, Any] | list[dict[str, Any]],
    k: int = 5,
    total_relevant: int | None = None,
) -> dict[str, float]:
    """Compute binary-relevance metrics using an independent qrel denominator."""
    targets = _iter_targets(expected)
    indep_rel = total_relevant if total_relevant is not None else max(1, len(targets))
    top_k = results[:k]
    rels = [1 if _is_relevant(r, expected) else 0 for r in top_k]
    tp = sum(rels)

    # Track distinct matched targets for multi-doc / conflict recall
    matched_targets = sum(
        1 for t in targets if any(_matches_target(r, t) for r in top_k)
    )
    recall_denom = max(1, len(targets)) if len(targets) > 1 else max(1, indep_rel)
    recall_num = matched_targets if len(targets) > 1 else tp

    if tp == 0:
        return {
            f"Precision@{k}": 0.0,
            f"Recall@{k}": 0.0,
            f"HitRate@{k}": 0.0,
            "MRR": 0.0,
            f"MAP@{k}": 0.0,
            f"NDCG@{k}": 0.0,
        }

    precision = tp / k
    recall = min(1.0, recall_num / recall_denom)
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
    map_k = min(1.0, ap_sum / max(1, min(indep_rel, k)))

    dcg = sum(rel / math.log2(idx + 1) for idx, rel in enumerate(rels, start=1))
    ideal_rels = [1] * max(1, min(indep_rel, k))
    idcg = sum(rel / math.log2(idx + 1) for idx, rel in enumerate(ideal_rels, start=1))
    ndcg = min(1.0, dcg / idcg) if idcg > 0 else 0.0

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
    """Compute aggregate metrics with independent denominators and separate buckets.

    Separates:
      - answer / conflict queries with qrels -> retrieval metrics
      - refuse queries -> reported separately (no fake qrel denominator)
      - unresolved queries -> excluded from metrics and reported separately
      - technical errors -> recorded separately without aborting the batch
    """
    if not queries:
        return {
            "aggregate": {},
            "denominator": 0,
            "total_queries": 0,
            "unresolved_count": 0,
            "refuse_count": 0,
            "conflict_count": 0,
            "error_count": 0,
            "per_query": [],
            "refuse_cases": [],
            "conflict_cases": [],
            "unresolved_cases": [],
            "error_cases": [],
        }

    per_query: list[dict[str, Any]] = []
    refuse_cases: list[dict[str, Any]] = []
    conflict_cases: list[dict[str, Any]] = []
    unresolved_cases: list[dict[str, Any]] = []
    error_cases: list[dict[str, Any]] = []
    metric_keys = [f"Precision@{k}", f"Recall@{k}", f"HitRate@{k}", "MRR", f"MAP@{k}", f"NDCG@{k}"]
    sums = {m: 0.0 for m in metric_keys}
    scored_count = 0

    for q in queries:
        status = q.get("status", "answer")
        if status == "unresolved":
            unresolved_cases.append(
                {
                    "id": q.get("id"),
                    "query": q["query"],
                    "expected": q.get("expected"),
                    "status": "unresolved",
                    "reason": q.get("reason", "unresolved_ground_truth"),
                    "audit_evidence": q.get("audit_evidence"),
                }
            )
            continue

        try:
            results = search_fn(q["query"], k)
        except Exception as exc:
            error_cases.append(
                {
                    "id": q.get("id"),
                    "query": q["query"],
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue

        top_k_summary = [
            {
                "chunk_id": r["chunk_id"],
                "document_id": (r.get("metadata") or {}).get("document_id"),
                "pdf_page": (r.get("metadata") or {}).get("pdf_page"),
                "evidence_id": (r.get("metadata") or {}).get("evidence_id"),
                "type": (r.get("metadata") or {}).get("type"),
            }
            for r in results[:k]
        ]

        if status == "refuse":
            refuse_cases.append(
                {
                    "id": q.get("id"),
                    "query": q["query"],
                    "status": "refuse",
                    "top_k": top_k_summary,
                }
            )
            continue

        q_scores = score_single_query(
            results,
            q["expected"],
            k=k,
            total_relevant=q.get("total_relevant"),
        )
        scored_count += 1
        for m in metric_keys:
            sums[m] += q_scores[m]

        entry = {
            "id": q.get("id"),
            "query": q["query"],
            "status": status,
            "expected": q["expected"],
            "top_k": top_k_summary,
            "scores": q_scores,
        }
        per_query.append(entry)
        if status == "conflict":
            conflict_cases.append(entry)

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
        "refuse_count": len(refuse_cases),
        "conflict_count": len(conflict_cases),
        "error_count": len(error_cases),
        "per_query": per_query,
        "refuse_cases": refuse_cases,
        "conflict_cases": conflict_cases,
        "unresolved_cases": unresolved_cases,
        "error_cases": error_cases,
    }
