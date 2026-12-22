"""Chart-aware serializer for Phase 4."""

from __future__ import annotations

from typing import Any


def serialize_chart(
    chart_data: dict[str, Any],
    max_chars: int = 1200,
) -> list[dict[str, Any]]:
    """Serialize a Phase 2 chart JSON into searchable text blocks.

    Preserves chart title, type, axes, units, legend, series, and extracted
    data points without estimating or fabricating missing values.
    """
    title = (chart_data.get("chart_title") or "").strip()
    chart_type = (chart_data.get("chart_type") or "").strip()
    units = chart_data.get("units")
    x_labels = chart_data.get("x_axis_labels") or []
    y_labels = chart_data.get("y_axis_labels") or []
    legend = chart_data.get("legend") or []
    series_names = chart_data.get("series_names") or []
    source_notes = (chart_data.get("source_notes") or "").strip()

    header_lines: list[str] = []
    if title:
        header_lines.append(f"Chart — {title}" + (f" ({chart_type})" if chart_type else ""))
    elif chart_type:
        header_lines.append(f"Chart ({chart_type})")
    if units:
        header_lines.append(f"Units: {units}")
    if x_labels:
        header_lines.append("X-axis: " + ", ".join(str(x) for x in x_labels))
    if y_labels:
        header_lines.append("Y-axis: " + ", ".join(str(y) for y in y_labels))
    if legend:
        header_lines.append("Legend: " + ", ".join(str(l) for l in legend))
    if series_names:
        header_lines.append("Series: " + ", ".join(str(s) for s in series_names))

    body_lines: list[str] = []
    series_data = chart_data.get("series_data")
    if isinstance(series_data, dict):
        for s_name, pts in series_data.items():
            body_lines.append(f"{s_name}: {pts}")
    elif isinstance(series_data, list):
        for pt in series_data:
            body_lines.append(str(pt))

    data_values = chart_data.get("data_values")
    if data_values and not body_lines:
        body_lines.append(f"Values: {data_values}")

    for text_field in ("raw_chart_table_text", "native_text_in_region", "ocr_text"):
        val = (chart_data.get(text_field) or "").strip()
        if val and val not in body_lines:
            body_lines.append(val)

    if source_notes:
        body_lines.append(f"Notes: {source_notes}")

    prefix = "\n".join(header_lines)
    if not body_lines:
        return [{"text": prefix}] if prefix else []

    blocks: list[dict[str, Any]] = []
    cur: list[str] = []
    cur_len = len(prefix) + 1
    for line in body_lines:
        if cur and cur_len + len(line) + 1 > max_chars:
            text = f"{prefix}\n" + "\n".join(cur) if prefix else "\n".join(cur)
            blocks.append({"text": text})
            cur = [line]
            cur_len = len(prefix) + 1 + len(line) + 1
        else:
            cur.append(line)
            cur_len += len(line) + 1

    if cur:
        text = f"{prefix}\n" + "\n".join(cur) if prefix else "\n".join(cur)
        blocks.append({"text": text})

    return blocks
