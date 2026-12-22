"""Table-aware serializer for Phase 4."""

from __future__ import annotations

from typing import Any


def _format_cell(val: Any) -> str:
    if val is None or val == "":
        return "missing"
    return str(val).strip()


def serialize_table(
    table_data: dict[str, Any],
    max_chars: int = 1200,
) -> list[dict[str, Any]]:
    """Serialize a Phase 2 table JSON into one or more searchable text blocks.

    Repeats table caption/title and column headers in each block when splitting
    large tables by logical row groups.
    """
    table_id = table_data.get("table_id") or ""
    caption = (table_data.get("caption") or "").strip()
    headers = table_data.get("headers") or []
    rows = table_data.get("rows") or []

    header_parts: list[str] = []
    if caption:
        header_parts.append(f"Table ({table_id}) — {caption}" if table_id else f"Table — {caption}")
    elif table_id:
        header_parts.append(f"Table ({table_id})")

    flat_headers = [str(h).strip() for h in headers if h is not None and str(h).strip()]
    if flat_headers:
        header_parts.append("Headers: " + " | ".join(flat_headers))

    prefix = "\n".join(header_parts)
    if not rows:
        if not prefix:
            return []
        return [{"text": prefix, "row_indices": []}]

    row_lines: list[tuple[int, str]] = []
    for idx, row in enumerate(rows):
        if isinstance(row, dict):
            pairs = [f"{k}: {_format_cell(v)}" for k, v in row.items()]
            row_lines.append((idx, " | ".join(pairs)))
        elif isinstance(row, list):
            if flat_headers and len(flat_headers) == len(row):
                pairs = [f"{h}: {_format_cell(v)}" for h, v in zip(flat_headers, row)]
                row_lines.append((idx, " | ".join(pairs)))
            else:
                row_lines.append((idx, " | ".join(_format_cell(v) for v in row)))
        else:
            row_lines.append((idx, _format_cell(row)))

    blocks: list[dict[str, Any]] = []
    cur_lines: list[str] = []
    cur_indices: list[int] = []
    cur_len = len(prefix) + 1

    for idx, line in row_lines:
        if cur_lines and cur_len + len(line) + 1 > max_chars:
            text = f"{prefix}\n" + "\n".join(cur_lines) if prefix else "\n".join(cur_lines)
            blocks.append({"text": text, "row_indices": cur_indices})
            cur_lines = [line]
            cur_indices = [idx]
            cur_len = len(prefix) + 1 + len(line) + 1
        else:
            cur_lines.append(line)
            cur_indices.append(idx)
            cur_len += len(line) + 1

    if cur_lines:
        text = f"{prefix}\n" + "\n".join(cur_lines) if prefix else "\n".join(cur_lines)
        blocks.append({"text": text, "row_indices": cur_indices})

    return blocks
