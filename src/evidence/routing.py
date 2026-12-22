"""Ready vs review partitioning logic for Phase 3."""

from __future__ import annotations

from typing import Any


def route_record(
    source: dict[str, Any],
    clean_text: str | None,
    observations: list[dict[str, Any]],
    geometry_ok: bool,
    geometry_reason: str | None,
    asset_reasons: list[str],
    context_reasons: list[str],
    number_reasons: list[str],
    is_running_hf: bool = False,
    accept_unverified: bool = False,
) -> tuple[str, list[str]]:
    """Determine whether a record enters 'ready' or 'review' with reason codes.

    Only verified records from successful extractions with valid geometry,
    assets, and context can enter 'ready'.
    """
    reasons: list[str] = []

    if source.get("extraction_status") != "success":
        reasons.append(f"extraction_status_{source.get('extraction_status')}")

    if source.get("verification_status") != "verified" and not accept_unverified:
        reasons.append(f"verification_status_{source.get('verification_status')}")

    if not geometry_ok and geometry_reason:
        reasons.append(geometry_reason)

    reasons.extend(asset_reasons)
    reasons.extend(context_reasons)
    reasons.extend(number_reasons)

    if is_running_hf:
        reasons.append("repeated_running_header_or_footer")

    # Deduplicate reasons while preserving order
    unique_reasons = list(dict.fromkeys(reasons))
    partition = "ready" if not unique_reasons else "review"
    return partition, unique_reasons
