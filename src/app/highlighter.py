"""PDF page highlight renderer for Phase 10."""

from __future__ import annotations

import json
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw


def _doc_filename(document_id: str, inventory_path: Path) -> str:
    inv = json.loads(inventory_path.read_text(encoding="utf-8"))
    for d in inv:
        if d.get("document_id") == document_id:
            return d["filename"]
    raise FileNotFoundError(f"Document ID '{document_id}' not found in {inventory_path}")


def render_page_highlights(
    document_id: str,
    pdf_page: int,
    bboxes: list[list[float]],
    data_dir: Path = Path("Data"),
    dpi: int = 150,
) -> Image.Image:
    """Render a PDF page as a PIL Image with semi-transparent highlights over all bboxes."""
    filename = _doc_filename(document_id, data_dir / "inspection" / "document_inventory.json")
    pdf_path = data_dir / filename
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        page = pdf[pdf_page - 1]
        scale = dpi / 72.0
        img = page.render(scale=scale).to_pil().convert("RGBA")
    finally:
        pdf.close()

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for bbox in bboxes:
        x0, y0, x1, y1 = [v * scale for v in bbox]
        draw.rectangle([x0, y0, x1, y1], fill=(255, 215, 0, 80), outline=(255, 140, 0, 230), width=3)
    return Image.alpha_composite(img, overlay).convert("RGB")


def render_citation_highlight(
    document_id: str,
    pdf_page: int,
    bbox: list[float],
    data_dir: Path = Path("Data"),
    dpi: int = 150,
) -> Image.Image:
    """Render a single bbox highlight on a PDF page."""
    return render_page_highlights(document_id, pdf_page, [bbox], data_dir=data_dir, dpi=dpi)
