"""Fast-first 3-level chart extraction with strict completeness validation:
Level 1: Native PDF vector + text extraction (pypdfium2 / pdfplumber)
Level 2: Lightweight OCR + OpenCV geometry/color association (PaddleOCR + cv2)
Level 3: PP-Chart2Table fallback (handled by ChartExtractor)
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Sequence

import cv2
import numpy as np

NUMERIC_RE = re.compile(r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?$")
UNIT_RE = re.compile(r"(?i)\b(per\s*cent|percent|%|crore|lakh|rs\.?|inr|₹|usd|\$|billion|million|thousand)\b")
TITLE_RE = re.compile(r"(?i)^(?:chart|figure|fig\.?|graph)\s*[\dIVXLC]+")


def _parse_number(token: str) -> float | None:
    cleaned = token.strip().replace(",", "").rstrip("%")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _color_to_rgb_key(color: Any) -> tuple[int, int, int] | None:
    """Normalize pdfplumber RGB/CMYK/Gray color to an 8-bit RGB tuple for matching."""
    if color is None:
        return None
    if isinstance(color, (int, float)):
        g = int(max(0, min(255, round(float(color) * 255))))
        return (g, g, g)
    if isinstance(color, (list, tuple)):
        vals = [float(v) for v in color]
        if len(vals) == 1:
            g = int(max(0, min(255, round(vals[0] * 255))))
            return (g, g, g)
        if len(vals) == 3:
            return tuple(int(max(0, min(255, round(v * 255)))) for v in vals)  # type: ignore[return-value]
        if len(vals) == 4:
            c, m, y, k = vals
            r = int(max(0, min(255, round(255 * (1 - c) * (1 - k)))))
            g = int(max(0, min(255, round(255 * (1 - m) * (1 - k)))))
            b = int(max(0, min(255, round(255 * (1 - y) * (1 - k)))))
            return (r, g, b)
    return None


def _is_neutral_gray(rgb: tuple[int, int, int] | None, tol: int = 22) -> bool:
    if rgb is None:
        return True
    r, g, b = rgb
    return (max(r, g, b) - min(r, g, b)) <= tol


def _fit_linear_y_scale(ticks: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Fit value = slope * y_coord + intercept from (y_center, numeric_value) ticks."""
    if len(ticks) < 2:
        return None
    ys = np.array([t[0] for t in ticks], dtype=float)
    vs = np.array([t[1] for t in ticks], dtype=float)
    if np.ptp(ys) < 1e-3:
        return None
    slope, intercept = np.polyfit(ys, vs, 1)
    preds = slope * ys + intercept
    v_range = max(1e-6, float(np.ptp(vs)))
    max_err = float(np.max(np.abs(preds - vs)))
    if max_err / v_range > 0.08:
        return None
    return float(slope), float(intercept)


def _cluster_words_into_lines(words: list[dict[str, Any]], y_tol: float = 4.0) -> list[list[dict[str, Any]]]:
    if not words:
        return []
    sorted_w = sorted(words, key=lambda w: (float(w["top"]), float(w["x0"])))
    lines: list[list[dict[str, Any]]] = [[sorted_w[0]]]
    for w in sorted_w[1:]:
        if abs(float(w["top"]) - float(lines[-1][0]["top"])) <= y_tol:
            lines[-1].append(w)
        else:
            lines.append([w])
    for ln in lines:
        ln.sort(key=lambda w: float(w["x0"]))
    return lines


def _cluster_words_2d(
    words: list[dict[str, Any]],
    dx_max: float = 36.0,
    dy_max: float = 22.0,
) -> list[list[dict[str, Any]]]:
    """Cluster words into 2D spatial blocks using connected components."""
    n = len(words)
    if n == 0:
        return []
    visited = [False] * n
    clusters: list[list[dict[str, Any]]] = []

    def _near(a: dict[str, Any], b: dict[str, Any]) -> bool:
        h_gap = max(0.0, max(float(a["x0"]), float(b["x0"])) - min(float(a["x1"]), float(b["x1"])))
        v_gap = max(0.0, max(float(a["top"]), float(b["top"])) - min(float(a["bottom"]), float(b["bottom"])))
        return h_gap <= dx_max and v_gap <= dy_max

    for i in range(n):
        if visited[i]:
            continue
        stack = [i]
        visited[i] = True
        comp: list[dict[str, Any]] = []
        while stack:
            cur = stack.pop()
            comp.append(words[cur])
            for j in range(n):
                if not visited[j] and _near(words[cur], words[j]):
                    visited[j] = True
                    stack.append(j)
        comp.sort(key=lambda w: (round(float(w["top"]) / 5.0), float(w["x0"])))
        clusters.append(comp)
    return clusters


def _reconstruct_x_axis_labels(
    x_words: list[dict[str, Any]],
    pdfium_page: Any = None,
    page_height_pt: float = 0.0,
) -> list[tuple[float, str]]:
    """Reconstruct horizontal or multi-token rotated X-axis labels using general spatial logic."""
    if not x_words:
        return []

    y_span = max(float(w["bottom"]) for w in x_words) - min(float(w["top"]) for w in x_words)
    has_non_upright = any(w.get("upright") is False for w in x_words)
    has_tall = any((float(w["bottom"]) - float(w["top"])) > (float(w["x1"]) - float(w["x0"])) * 1.3 for w in x_words)

    if has_non_upright or has_tall or y_span > 16.0:
        # Group tokens into vertical columns by x-center proximity
        cols: list[list[dict[str, Any]]] = []
        for w in sorted(x_words, key=lambda w: (float(w["x0"]) + float(w["x1"])) / 2.0):
            cx = (float(w["x0"]) + float(w["x1"])) / 2.0
            if cols:
                prev_cx = sum((float(p["x0"]) + float(p["x1"])) / 2.0 for p in cols[-1]) / len(cols[-1])
                if abs(cx - prev_cx) <= 5.5:
                    cols[-1].append(w)
                    continue
            cols.append([w])

        labels: list[tuple[float, str]] = []
        tp = pdfium_page.get_textpage() if (pdfium_page is not None and page_height_pt > 0) else None
        try:
            for col in cols:
                cx = sum((float(w["x0"]) + float(w["x1"])) / 2.0 for w in col) / len(col)
                if tp is not None:
                    bx0 = min(float(w["x0"]) for w in col) - 1.0
                    bx1 = max(float(w["x1"]) for w in col) + 1.0
                    by0 = min(float(w["top"]) for w in col) - 1.0
                    by1 = max(float(w["bottom"]) for w in col) + 1.0
                    txt = tp.get_text_bounded(
                        left=bx0,
                        bottom=page_height_pt - by1,
                        right=bx1,
                        top=page_height_pt - by0,
                    )
                    if txt and txt.strip():
                        labels.append((cx, " ".join(txt.strip().split())))
                        continue
                # Fallback if PDFium page not passed: sort bottom-to-top
                col_sorted = sorted(col, key=lambda w: float(w["bottom"]), reverse=True)
                parts = [
                    (str(w["text"])[::-1] if w.get("upright") is False else str(w["text"]))
                    for w in col_sorted
                ]
                labels.append((cx, " ".join(parts)))
        finally:
            if tp is not None:
                tp.close()
        return labels

    # Standard horizontal X-axis labels on the top row below X-axis
    min_top = min(float(w["top"]) for w in x_words)
    first_row = [w for w in x_words if abs(float(w["top"]) - min_top) <= 8.0]
    return [
        ((float(w["x0"]) + float(w["x1"])) / 2.0, str(w["text"]))
        for w in sorted(first_row, key=lambda w: float(w["x0"]))
    ]


def extract_chart_level1_native(
    plumber_page: Any,
    bbox_pt_tl: Sequence[float],
    pdfium_page: Any = None,
    page_height_pt: float = 0.0,
) -> dict[str, Any]:
    """Level 1: Extract chart structure, exact printed values, and vector series via pdfplumber/PDFium."""
    x0, y0, x1, y1 = (float(v) for v in bbox_pt_tl[:4])
    crop = plumber_page.crop((x0, y0, x1, y1))
    words = crop.extract_words(
        keep_blank_chars=False,
        x_tolerance=2,
        y_tolerance=2,
        extra_attrs=["upright"],
    ) or []
    lines = crop.lines or []
    curves = crop.curves or []
    rects = crop.rects or []

    if len(words) < 3:
        return {"status": "insufficient", "reason": "too_few_native_words", "native_word_count": len(words)}

    word_lines = _cluster_words_into_lines(words, y_tol=4.5)
    chart_title: str | None = None
    units: list[str] = []
    for ln in word_lines[:3]:
        ln_text = " ".join(w["text"] for w in ln).strip()
        if TITLE_RE.match(ln_text):
            chart_title = ln_text
            break
    for ln in word_lines:
        ln_text = " ".join(w["text"] for w in ln).strip()
        for m in UNIT_RE.finditer(ln_text):
            u = m.group(0).strip()
            if u.lower() not in [x.lower() for x in units]:
                units.append(u)

    region_w = max(1.0, x1 - x0)
    region_h = max(1.0, y1 - y0)

    vert_lines = [
        ln for ln in lines
        if abs(float(ln["x1"]) - float(ln["x0"])) <= 3.0
        and (float(ln["bottom"]) - float(ln["top"])) >= 0.25 * region_h
    ]
    horiz_lines = [
        ln for ln in lines
        if abs(float(ln["bottom"]) - float(ln["top"])) <= 3.0
        and (float(ln["x1"]) - float(ln["x0"])) >= 0.30 * region_w
    ]

    if vert_lines and horiz_lines:
        def _ytick_score(vl: dict[str, Any]) -> tuple[int, float]:
            vx = float(vl["x0"])
            vy0, vy1 = float(vl["top"]), float(vl["bottom"])
            cnt = 0
            for w in words:
                wx_mid = (float(w["x0"]) + float(w["x1"])) / 2.0
                wy_mid = (float(w["top"]) + float(w["bottom"])) / 2.0
                if (vx - 45.0) <= wx_mid <= (vx + 4.0) and (vy0 - 8.0) <= wy_mid <= (vy1 + 8.0):
                    if _parse_number(w["text"]) is not None:
                        cnt += 1
            return (cnt, vy1 - vy0)

        y_axis = max(vert_lines, key=_ytick_score)
        y_bot = float(y_axis["bottom"])
        y_x0 = float(y_axis["x0"])
        cand_h = [hl for hl in horiz_lines if float(hl["x0"]) <= y_x0 + 10.0 and float(hl["x1"]) > y_x0 + 20.0]
        x_axis = min(cand_h or horiz_lines, key=lambda hl: abs(float(hl["bottom"]) - y_bot))

        plot_x0 = float(y_axis["x0"])
        plot_x1 = float(x_axis["x1"])
        plot_y0 = float(y_axis["top"])
        plot_y1 = float(x_axis["bottom"])

        if plot_x1 > plot_x0 + 20 and plot_y1 > plot_y0 + 20:
            return _extract_cartesian_native(
                words=words,
                lines=lines,
                curves=curves,
                rects=rects,
                plot_box=(plot_x0, plot_y0, plot_x1, plot_y1),
                chart_title=chart_title,
                units=units,
                pdfium_page=pdfium_page,
                page_height_pt=page_height_pt,
            )

    return _extract_labeled_non_cartesian_native(
        words=words,
        chart_title=chart_title,
        units=units,
    )


def _extract_cartesian_native(
    words: list[dict[str, Any]],
    lines: list[dict[str, Any]],
    curves: list[dict[str, Any]],
    rects: list[dict[str, Any]],
    plot_box: tuple[float, float, float, float],
    chart_title: str | None,
    units: list[str],
    pdfium_page: Any = None,
    page_height_pt: float = 0.0,
) -> dict[str, Any]:
    px0, py0, px1, py1 = plot_box

    y_ticks: list[tuple[float, float, str]] = []
    for w in words:
        wx_mid = (float(w["x0"]) + float(w["x1"])) / 2.0
        wy_mid = (float(w["top"]) + float(w["bottom"])) / 2.0
        if (px0 - 45.0) <= wx_mid <= (px0 + 4.0) and (py0 - 8.0) <= wy_mid <= (py1 + 8.0):
            val = _parse_number(w["text"])
            if val is not None:
                y_ticks.append((wy_mid, val, w["text"]))

    y_scale = _fit_linear_y_scale([(t[0], t[1]) for t in y_ticks])

    x_words = [
        w for w in words
        if float(w["top"]) >= (py1 - 2.0)
        and float(w["bottom"]) <= (py1 + 56.0)
        and float(w["x1"]) >= (px0 - 10.0)
        and float(w["x0"]) <= (px1 + 15.0)
    ]
    x_labels = _reconstruct_x_axis_labels(x_words, pdfium_page=pdfium_page, page_height_pt=page_height_pt)

    # Detect legend swatches (colored horizontal segments) and isolate each label
    swatches: list[dict[str, Any]] = []
    for ln in lines:
        rgb = _color_to_rgb_key(ln.get("stroking_color"))
        w_len = float(ln["x1"]) - float(ln["x0"])
        if not _is_neutral_gray(rgb) and 5.0 <= w_len <= 32.0 and abs(float(ln["bottom"]) - float(ln["top"])) <= 3.0:
            swatches.append({
                "x0": float(ln["x0"]),
                "x1": float(ln["x1"]),
                "y": (float(ln["top"]) + float(ln["bottom"])) / 2.0,
                "rgb": rgb,
            })
    swatches.sort(key=lambda s: (round(s["y"] / 6.0), s["x0"]))

    legend_items: list[dict[str, Any]] = []
    for idx, sw in enumerate(swatches):
        next_x0 = 1e9
        for nxt in swatches[idx + 1:]:
            if abs(nxt["y"] - sw["y"]) <= 8.0:
                next_x0 = nxt["x0"]
                break
        adj = [
            w["text"] for w in sorted(words, key=lambda w: float(w["x0"]))
            if abs(((float(w["top"]) + float(w["bottom"])) / 2.0) - sw["y"]) <= 6.0
            and sw["x1"] <= float(w["x0"]) < next_x0
            and float(w["x0"]) <= sw["x1"] + 130.0
        ]
        if adj:
            legend_items.append({"label": " ".join(adj), "rgb": sw["rgb"]})

    plot_w = px1 - px0
    series_list: list[dict[str, Any]] = []
    seen_curves: set[tuple[int, int]] = set()
    for c in curves:
        pts = c.get("pts") or []
        cw = float(c["x1"]) - float(c["x0"])
        if len(pts) >= 4 and cw >= 0.25 * plot_w:
            rgb = _color_to_rgb_key(c.get("stroking_color"))
            key = (len(pts), round(float(c["top"])))
            if key in seen_curves:
                continue
            seen_curves.add(key)

            series_name = _match_color_to_legend(rgb, legend_items) or f"Series {len(series_list) + 1}"
            sampled_points: list[dict[str, Any]] = []
            if y_scale is not None and x_labels:
                slope, intercept = y_scale
                pts_sorted = sorted(pts, key=lambda p: float(p[0]))
                xs_arr = np.array([float(p[0]) for p in pts_sorted])
                ys_arr = np.array([float(p[1]) for p in pts_sorted])
                for lx, xlabel in x_labels:
                    if xs_arr[0] - 8.0 <= lx <= xs_arr[-1] + 8.0:
                        y_interp = float(np.interp(lx, xs_arr, ys_arr))
                        v_est = round(slope * y_interp + intercept, 2)
                        sampled_points.append({
                            "x_label": xlabel,
                            "y_pt": round(y_interp, 2),
                            "value": v_est,
                            "value_source": "vector_geometry_inferred",
                        })
            series_list.append({
                "series_name": series_name,
                "chart_primitive": "line_curve",
                "rgb_color": rgb,
                "points": sampled_points,
            })

    bar_rects = [
        r for r in rects
        if float(r["x0"]) >= px0 - 2.0 and float(r["x1"]) <= px1 + 2.0
        and float(r["top"]) >= py0 - 2.0 and float(r["bottom"]) <= py1 + 2.0
        and 3.0 <= (float(r["x1"]) - float(r["x0"])) <= 0.25 * plot_w
        and (float(r["bottom"]) - float(r["top"])) >= 2.0
        and not _is_neutral_gray(_color_to_rgb_key(r.get("non_stroking_color")))
    ]
    if bar_rects and y_scale is not None:
        slope, intercept = y_scale
        bars_by_color: dict[tuple[int, int, int] | None, list[dict[str, Any]]] = {}
        for br in sorted(bar_rects, key=lambda r: float(r["x0"])):
            rgb = _color_to_rgb_key(br.get("non_stroking_color"))
            bx_mid = (float(br["x0"]) + float(br["x1"])) / 2.0
            nearest_x = min(x_labels, key=lambda xl: abs(xl[0] - bx_mid))[1] if x_labels else str(round(bx_mid, 1))
            v_est = round(slope * float(br["top"]) + intercept, 2)
            bars_by_color.setdefault(rgb, []).append({
                "x_label": nearest_x,
                "y_pt": round(float(br["top"]), 2),
                "value": v_est,
                "value_source": "vector_geometry_inferred",
            })
        for rgb, pts in bars_by_color.items():
            sname = _match_color_to_legend(rgb, legend_items) or f"Bar Series {len(series_list) + 1}"
            series_list.append({
                "series_name": sname,
                "chart_primitive": "bar_rect",
                "rgb_color": rgb,
                "points": pts,
            })

    # Extract printed data values inside plot area and associate with nearest x_label & series
    printed_values: list[dict[str, Any]] = []
    for w in words:
        wx_mid = (float(w["x0"]) + float(w["x1"])) / 2.0
        wy_mid = (float(w["top"]) + float(w["bottom"])) / 2.0
        if (px0 + 2.0) <= wx_mid <= (px1 + 8.0) and (py0 - 5.0) <= wy_mid <= (py1 - 2.0):
            val = _parse_number(w["text"])
            if val is not None:
                nearest_x = min(x_labels, key=lambda xl: abs(xl[0] - wx_mid))[1] if x_labels else None
                nearest_series = _associate_printed_to_series(val, nearest_x, wy_mid, series_list)
                printed_values.append({
                    "text": w["text"],
                    "value": val,
                    "x_label": nearest_x,
                    "series_name": nearest_series,
                    "x": round(wx_mid, 2),
                    "y": round(wy_mid, 2),
                    "value_source": "printed_exact",
                })

    if bar_rects and curves:
        chart_type = "combined"
    elif bar_rects:
        chart_type = "bar"
    elif series_list:
        chart_type = "line"
    else:
        chart_type = "unknown"

    # Strict Completeness Validation
    completeness_issues: list[str] = []
    if y_scale is None:
        completeness_issues.append("missing_y_scale")
    if len(x_labels) < 2:
        completeness_issues.append("insufficient_x_labels")
    if not series_list:
        completeness_issues.append("no_series_detected")
    if any(not s["points"] for s in series_list):
        completeness_issues.append("series_missing_points")
    if legend_items:
        matched_names = {s["series_name"] for s in series_list}
        expected_names = {lg["label"] for lg in legend_items}
        missing_legend = expected_names - matched_names
        if missing_legend:
            completeness_issues.append(f"missing_legend_series:{sorted(missing_legend)}")

    if completeness_issues:
        status = "partial" if series_list else "insufficient"
        return {
            "status": status,
            "extraction_method": "level1_native_vector",
            "reason": ";".join(completeness_issues),
            "chart_title": chart_title,
            "chart_type": chart_type,
            "x_axis_labels": [xl[1] for xl in x_labels],
            "y_axis_labels": [t[2] for t in sorted(y_ticks, key=lambda t: t[1])],
            "legend": [lg["label"] for lg in legend_items],
            "series_names": [s["series_name"] for s in series_list],
            "series_data": series_list,
            "printed_exact_values": printed_values,
            "units": ", ".join(units) if units else None,
        }

    return {
        "status": "success",
        "extraction_method": "level1_native_vector",
        "chart_title": chart_title,
        "chart_type": chart_type,
        "x_axis_labels": [xl[1] for xl in x_labels],
        "y_axis_labels": [t[2] for t in sorted(y_ticks, key=lambda t: t[1])],
        "legend": [lg["label"] for lg in legend_items],
        "series_names": [s["series_name"] for s in series_list],
        "series_data": series_list,
        "printed_exact_values": printed_values,
        "units": ", ".join(units) if units else None,
    }


def _associate_printed_to_series(
    val: float,
    x_label: str | None,
    wy_mid: float,
    series_list: list[dict[str, Any]],
) -> str | None:
    if not series_list or x_label is None:
        return None
    best_name = None
    best_diff = 1e9
    for s in series_list:
        for pt in s.get("points", []):
            if pt.get("x_label") == x_label:
                diff = abs(float(pt["value"]) - val)
                if diff < best_diff:
                    best_diff = diff
                    best_name = s["series_name"]
    return best_name


def _extract_labeled_non_cartesian_native(
    words: list[dict[str, Any]],
    chart_title: str | None,
    units: list[str],
) -> dict[str, Any]:
    """Extract labeled non-Cartesian charts (e.g. pie/donut) via 2D spatial clustering."""
    clusters = _cluster_words_2d(words, dx_max=36.0, dy_max=22.0)
    paired_entries: list[dict[str, Any]] = []

    for comp in clusters:
        full_text = " ".join(w["text"] for w in comp).strip()
        if TITLE_RE.match(full_text) or "COMPOSITION OF" in full_text.upper():
            continue
        nums = [w["text"] for w in comp if NUMERIC_RE.match(w["text"].strip())]
        if nums:
            label_tokens = [
                w["text"] for w in comp
                if not NUMERIC_RE.match(w["text"].strip())
                and w["text"].strip() not in ("₹", "Crore", "crore", "%")
            ]
            label = " ".join(label_tokens).strip() or None
            if label is not None:
                paired_entries.append({
                    "label": label,
                    "printed_values": nums,
                    "raw_text": full_text,
                    "value_source": "printed_exact",
                })

    if len(paired_entries) >= 3:
        return {
            "status": "success",
            "extraction_method": "level1_native_vector",
            "chart_title": chart_title,
            "chart_type": "pie_or_labeled",
            "x_axis_labels": [e["label"] for e in paired_entries],
            "y_axis_labels": [],
            "legend": [e["label"] for e in paired_entries],
            "series_names": ["Printed Values"],
            "series_data": [],
            "printed_exact_values": paired_entries,
            "units": ", ".join(units) if units else None,
        }

    return {"status": "insufficient", "reason": "no_cartesian_axes_and_few_labeled_values"}


def _match_color_to_legend(
    rgb: tuple[int, int, int] | None,
    legend_items: list[dict[str, Any]],
) -> str | None:
    if rgb is None or not legend_items:
        return None
    best_label = None
    best_dist = 1e9
    for lg in legend_items:
        lrgb = lg.get("rgb")
        if lrgb is None:
            continue
        dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(rgb, lrgb)))
        if dist < best_dist and dist <= 75.0:
            best_dist = dist
            best_label = lg["label"]
    return best_label


def extract_chart_level2_ocr_cv(
    crop_image_path: Path,
    ocr_extractor: Any,
    chart_id: str,
    filename: str,
    physical_page_number: int,
    img_width: int,
    img_height: int,
    page_width_pt: float,
    page_height_pt: float,
    crop_origin_px: tuple[float, float],
) -> dict[str, Any]:
    """Level 2: Lightweight PaddleOCR + OpenCV axis/bar/value association."""
    ocr_res = ocr_extractor.extract_from_image(
        image_path=crop_image_path,
        region_id=chart_id,
        filename=filename,
        physical_page_number=physical_page_number,
        img_width=img_width,
        img_height=img_height,
        page_width_pt=page_width_pt,
        page_height_pt=page_height_pt,
        crop_origin_px=crop_origin_px,
    )
    blocks = ocr_res.get("blocks") or []
    img_bgr = cv2.imread(str(crop_image_path))
    if img_bgr is None or len(blocks) < 3:
        return {
            "status": "insufficient",
            "reason": "cv_load_or_ocr_blocks_insufficient",
            "ocr_text": ocr_res.get("text", ""),
        }

    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150)
    hough_lines = cv2.HoughLinesP(
        edges, 1, np.pi / 180, threshold=50, minLineLength=int(0.25 * min(w, h)), maxLineGap=10
    )

    vert_axes: list[tuple[int, int, int, int]] = []
    horiz_axes: list[tuple[int, int, int, int]] = []
    if hough_lines is not None:
        for line in hough_lines[:, 0, :]:
            lx0, ly0, lx1, ly1 = (int(v) for v in line)
            if abs(lx1 - lx0) <= 4 and abs(ly1 - ly0) >= int(0.25 * h):
                vert_axes.append((lx0, min(ly0, ly1), lx1, max(ly0, ly1)))
            elif abs(ly1 - ly0) <= 4 and abs(lx1 - lx0) >= int(0.30 * w):
                horiz_axes.append((min(lx0, lx1), ly0, max(lx0, lx1), ly1))

    if not vert_axes or not horiz_axes:
        return {
            "status": "insufficient",
            "reason": "cv_axes_not_detected",
            "ocr_text": ocr_res.get("text", ""),
        }

    pt_per_px_x = page_width_pt / max(1, img_width)
    pt_per_px_y = page_height_pt / max(1, img_height)
    ox_pt = crop_origin_px[0] * pt_per_px_x
    oy_pt = crop_origin_px[1] * pt_per_px_y

    def _cv_ytick_score(vl: tuple[int, int, int, int]) -> tuple[int, int]:
        vx_pt = ox_pt + vl[0] * pt_per_px_x
        vy0_pt = oy_pt + vl[1] * pt_per_px_y
        vy1_pt = oy_pt + vl[3] * pt_per_px_y
        cnt = 0
        for blk in blocks:
            bb = blk.get("bbox_pt_tl")
            txt = str(blk.get("extracted_text", "")).strip()
            if not bb or not txt:
                continue
            bx_mid = (bb[0] + bb[2]) / 2.0
            by_mid = (bb[1] + bb[3]) / 2.0
            if (vx_pt - 45.0) <= bx_mid <= (vx_pt + 5.0) and (vy0_pt - 10.0) <= by_mid <= (vy1_pt + 10.0):
                if _parse_number(txt) is not None:
                    cnt += 1
        return (cnt, vl[3] - vl[1])

    y_ax = max(vert_axes, key=_cv_ytick_score)
    x_ax = min(horiz_axes, key=lambda l: abs(l[1] - y_ax[3]))

    y_ax_x_pt = ox_pt + y_ax[0] * pt_per_px_x
    x_ax_y_pt = oy_pt + x_ax[1] * pt_per_px_y
    y_ax_top_pt = oy_pt + y_ax[1] * pt_per_px_y

    y_ticks: list[tuple[float, float, str]] = []
    x_labels: list[tuple[float, str]] = []
    printed_vals: list[dict[str, Any]] = []

    for blk in blocks:
        bb = blk.get("bbox_pt_tl")
        txt = str(blk.get("extracted_text", "")).strip()
        if not bb or not txt:
            continue
        bx_mid = (bb[0] + bb[2]) / 2.0
        by_mid = (bb[1] + bb[3]) / 2.0
        if (y_ax_x_pt - 45.0) <= bx_mid <= (y_ax_x_pt + 5.0) and y_ax_top_pt - 10.0 <= by_mid <= x_ax_y_pt + 10.0:
            v = _parse_number(txt)
            if v is not None:
                y_ticks.append((by_mid, v, txt))
        elif by_mid >= x_ax_y_pt - 2.0:
            x_labels.append((bx_mid, txt))
        elif bx_mid > y_ax_x_pt and y_ax_top_pt <= by_mid < x_ax_y_pt:
            v = _parse_number(txt)
            if v is not None:
                printed_vals.append({
                    "text": txt,
                    "value": v,
                    "value_source": "ocr_printed_exact",
                })

    y_scale = _fit_linear_y_scale([(t[0], t[1]) for t in y_ticks])
    if y_scale is not None and len(x_labels) >= 2 and len(printed_vals) >= 2:
        return {
            "status": "success",
            "extraction_method": "level2_ocr_cv",
            "chart_title": None,
            "chart_type": "cartesian_ocr_cv",
            "x_axis_labels": [xl[1] for xl in sorted(x_labels, key=lambda x: x[0])],
            "y_axis_labels": [t[2] for t in sorted(y_ticks, key=lambda t: t[1])],
            "legend": [],
            "series_names": ["OCR Printed Values"],
            "series_data": [],
            "printed_exact_values": printed_vals,
            "ocr_text": ocr_res.get("text", ""),
            "units": None,
        }

    return {
        "status": "insufficient",
        "reason": f"level2_incomplete(y_scale={y_scale is not None},x_labels={len(x_labels)},printed={len(printed_vals)})",
        "ocr_text": ocr_res.get("text", ""),
    }
