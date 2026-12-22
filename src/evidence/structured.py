"""Structured chart and table JSON-to-text adapter for Phase 3."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def structured_json_to_text(
    asset_path: Path | None,
    content_type: str | None,
) -> tuple[str | None, str | None]:
    """Read a chart or table JSON file and render it as clear searchable text.

    Returns (rendered_text, error_reason). Never invents values.
    """
    if asset_path is None or not asset_path.exists():
        return None, None

    try:
        data: Any = json.loads(asset_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None, "malformed_structured_json"

    if not isinstance(data, dict) or not data:
        return None, "empty_structured_json"

    if content_type == "chart":
        raw_text = data.get("raw_chart_table_text")
        if isinstance(raw_text, str) and raw_text.strip():
            return raw_text.strip(), None

        parts: list[str] = []
        if data.get("chart_title"):
            parts.append(str(data["chart_title"]))
        if data.get("series_names"):
            parts.append("Series: " + ", ".join(str(s) for s in data["series_names"]))
        if data.get("x_axis_labels"):
            parts.append("Categories: " + ", ".join(str(x) for x in data["x_axis_labels"]))
        if data.get("data_values"):
            parts.append("Values: " + json.dumps(data["data_values"], ensure_ascii=False))
        rendered = "\n".join(parts).strip()
        return (rendered, None) if rendered else (None, "empty_structured_json")

    if content_type == "table":
        parts = []
        if data.get("caption"):
            parts.append(str(data["caption"]))
        headers = data.get("headers") or []
        if headers:
            parts.append(" | ".join(str(h or "").replace("\n", " ").strip() for h in headers))
        rows = data.get("rows") or []
        for row in rows:
            if isinstance(row, list):
                parts.append(" | ".join(str(c or "").replace("\n", " ").strip() for c in row))
        if data.get("notes"):
            parts.append("Notes: " + str(data["notes"]))
        rendered = "\n".join(p for p in parts if p).strip()
        return (rendered, None) if rendered else (None, "empty_structured_json")

    return None, None
