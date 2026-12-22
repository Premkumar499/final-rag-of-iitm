"""Conservative decimal parsing and numeric observation extraction."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

NUMBER = re.compile(
    r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|"
    r"[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?"
)

_CURRENCY_AMOUNT_RE = re.compile(
    r"(?P<currency>₹|Rs\.?|INR|USD|\$)\s*"
    r"(?P<amount>[+-]?(?:[0-9]+(?:,[0-9]{2,3})*)(?:\.[0-9]+)?)"
    r"(?:\s+(?P<scale>crore|lakh|million|billion|thousand))?",
    re.IGNORECASE,
)

_PERCENT_RE = re.compile(
    r"(?P<amount>[+-−]?(?:[0-9]+(?:,[0-9]{2,3})*)(?:\.[0-9]+)?)\s*%"
)

_UNIT_QUALIFIER_RE = re.compile(
    r"(?P<amount>[+-−]?(?:[0-9]+(?:,[0-9]{2,3})*)(?:\.[0-9]+)?)\s+"
    r"(?P<unit>mm|cm|m|km|kg|tonnes|million tonnes)"
    r"(?:\s*\((?P<qualifier>[^)]+)\))?",
    re.IGNORECASE,
)


def parse_amount(token: str | None) -> str | None:
    """Parse an isolated numeric token into a normalized decimal string.

    Returns None for explicit missing markers ('', '-', '—', '–', 'N/A').
    Raises ValueError('ambiguous_numeric_token') on malformed or uncertain tokens.
    """
    if token is None:
        return None
    value = token.strip().replace("−", "-")
    if value.casefold() in {"", "-", "—", "–", "n/a"}:
        return None
    if NUMBER.fullmatch(value) is None:
        raise ValueError("ambiguous_numeric_token")
    return format(Decimal(value.replace(",", "")), "f")


def extract_observations(
    clean_text: str | None,
    support_id: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Extract conservative numeric observations from cleaned text.

    Returns (observations, review_reasons). Never invents values.
    """
    if not clean_text:
        return [], []

    observations: list[dict[str, Any]] = []
    reasons: list[str] = []
    seen_spans: set[tuple[int, int]] = set()

    for match in _CURRENCY_AMOUNT_RE.finditer(clean_text):
        seen_spans.add(match.span())
        raw_curr = match.group("currency").upper()
        currency = "INR" if raw_curr in {"₹", "RS", "RS.", "INR"} else "USD"
        try:
            amount = parse_amount(match.group("amount"))
        except ValueError:
            reasons.append("ambiguous_numeric_token")
            continue
        obs: dict[str, Any] = {
            "amount": amount,
            "currency": currency,
            "support_id": support_id,
        }
        if match.group("scale"):
            obs["scale"] = match.group("scale").lower()
        observations.append(obs)

    for match in _PERCENT_RE.finditer(clean_text):
        if any(s <= match.start() < e for s, e in seen_spans):
            continue
        seen_spans.add(match.span())
        try:
            amount = parse_amount(match.group("amount"))
        except ValueError:
            reasons.append("ambiguous_numeric_token")
            continue
        observations.append(
            {
                "amount": amount,
                "unit": "percent",
                "support_id": support_id,
            }
        )

    for match in _UNIT_QUALIFIER_RE.finditer(clean_text):
        if any(s <= match.start() < e for s, e in seen_spans):
            continue
        seen_spans.add(match.span())
        try:
            amount = parse_amount(match.group("amount"))
        except ValueError:
            reasons.append("ambiguous_numeric_token")
            continue
        obs = {
            "amount": amount,
            "unit": match.group("unit").lower(),
            "support_id": support_id,
        }
        if match.group("qualifier"):
            obs["qualifier"] = match.group("qualifier").strip()
        observations.append(obs)

    return observations, reasons
