"""Table extractor for native PDF tables (pdfplumber) and scanned tables (Chandra API)."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Sequence

from src.extraction.chandra_client import ChandraClient, _iter_json_blocks
from src.extraction.coordinates import clamp_bbox


class _HTMLTableParser(HTMLParser):
    """Lightweight HTML table parser to extract structured rows from HTML tables."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._current_row: list[str] | None = None
        self._in_cell = False
        self._cell_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._current_row = []
        elif t in ("td", "th") and self._current_row is not None:
            self._in_cell = True
            self._cell_buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._in_cell and self._current_row is not None:
            self._current_row.append("".join(self._cell_buf).strip())
            self._in_cell = False
        elif t == "tr" and self._current_row is not None:
            if any(cell != "" for cell in self._current_row):
                self.rows.append(self._current_row)
            self._current_row = None

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_buf.append(data)


def parse_html_table(html_str: str) -> list[list[str]]:
    """Parse an HTML <table> string into a list of rows."""
    parser = _HTMLTableParser()
    parser.feed(html_str)
    return parser.rows


class TableExtractor:
    """Extracts native tables via pdfplumber and scanned/complex tables via Chandra API."""

    def __init__(self, client: ChandraClient | None = None) -> None:
        self._client = client

    def _ensure_client(self) -> ChandraClient:
        if self._client is None:
            self._client = ChandraClient()
        return self._client

    def extract_native_table(
        self,
        plumber_page: Any,
        table_id: str,
        document_id: str,
        filename: str,
        physical_page_number: int,
        bbox_pt_tl: Sequence[float] | None,
        page_width_pt: float,
        page_height_pt: float,
        crop_image_path: str | None = None,
    ) -> dict[str, Any]:
        """Extract structured table data from a native PDF page/region using pdfplumber."""
        try:
            target = plumber_page
            if bbox_pt_tl is not None:
                cb = clamp_bbox(bbox_pt_tl, page_width_pt, page_height_pt)
                if cb[2] > cb[0] and cb[3] > cb[1]:
                    target = plumber_page.crop((cb[0], cb[1], cb[2], cb[3]))

            found = target.find_tables()
            if not found:
                raw_tables = target.extract_tables(
                    table_settings={"vertical_strategy": "text", "horizontal_strategy": "text"}
                )
                if not raw_tables:
                    return {
                        "table_id": table_id,
                        "document_id": document_id,
                        "filename": filename,
                        "pdf_page": physical_page_number,
                        "caption": None,
                        "headers": [],
                        "rows": [],
                        "bbox": list(bbox_pt_tl) if bbox_pt_tl else None,
                        "coordinate_system": "pdf_pt_tl",
                        "crop_image_path": crop_image_path,
                        "extraction_method": "pdfplumber_table",
                        "status": "empty",
                        "verification_status": "unverified",
                        "error": "no_native_table_structure_detected",
                    }
                best = max(raw_tables, key=lambda t: len(t))
                cleaned = [[c if c is not None else "" for c in row] for row in best if any(row)]
                headers = cleaned[0] if cleaned else []
                rows = cleaned[1:] if len(cleaned) > 1 else []
                return {
                    "table_id": table_id,
                    "document_id": document_id,
                    "filename": filename,
                    "pdf_page": physical_page_number,
                    "caption": None,
                    "headers": headers,
                    "rows": rows,
                    "bbox": list(bbox_pt_tl) if bbox_pt_tl else None,
                    "coordinate_system": "pdf_pt_tl",
                    "crop_image_path": crop_image_path,
                    "extraction_method": "pdfplumber_table",
                    "status": "success" if cleaned else "empty",
                    "verification_status": "unverified",
                    "error": None,
                }

            best_tbl = max(found, key=lambda t: len(t.cells))
            extracted = best_tbl.extract() or []
            cleaned = [[c if c is not None else "" for c in row] for row in extracted if any(row)]
            headers = cleaned[0] if cleaned else []
            rows = cleaned[1:] if len(cleaned) > 1 else []
            tbl_bbox = clamp_bbox(best_tbl.bbox, page_width_pt, page_height_pt)

            return {
                "table_id": table_id,
                "document_id": document_id,
                "filename": filename,
                "pdf_page": physical_page_number,
                "caption": None,
                "headers": headers,
                "rows": rows,
                "bbox": tbl_bbox,
                "coordinate_system": "pdf_pt_tl",
                "crop_image_path": crop_image_path,
                "extraction_method": "pdfplumber_table",
                "status": "success" if cleaned else "empty",
                "verification_status": "unverified",
                "error": None,
            }
        except Exception as exc:
            return {
                "table_id": table_id,
                "document_id": document_id,
                "filename": filename,
                "pdf_page": physical_page_number,
                "caption": None,
                "headers": [],
                "rows": [],
                "bbox": list(bbox_pt_tl) if bbox_pt_tl else None,
                "coordinate_system": "pdf_pt_tl",
                "crop_image_path": crop_image_path,
                "extraction_method": "pdfplumber_table",
                "status": "failed",
                "verification_status": "unverified",
                "error": str(exc),
            }

    def extract_scanned_table(
        self,
        crop_image_path: Path,
        table_id: str,
        document_id: str,
        filename: str,
        physical_page_number: int,
        bbox_pt_tl: Sequence[float] | None,
    ) -> dict[str, Any]:
        """Extract structured table data from a table crop image using Chandra API."""
        try:
            client = self._ensure_client()
            payload = client.convert_image(
                image_path=crop_image_path,
                mode=client.config.table_mode,
                extras=None,
                output_format="json",
            )
            blocks = _iter_json_blocks(payload.get("json") or {})
            html_tables: list[str] = []
            raw_items: list[dict[str, Any]] = []

            for blk in blocks:
                btype = str(blk.get("block_type") or blk.get("type") or "")
                html_val = str(blk.get("html") or "")
                if btype == "Table" or "<table" in html_val.lower():
                    if html_val:
                        html_tables.append(html_val)
                    raw_items.append({
                        "block_type": btype,
                        "html": html_val,
                        "bbox": blk.get("bbox"),
                    })

            parsed_rows = parse_html_table(html_tables[0]) if html_tables else []
            headers = parsed_rows[0] if parsed_rows else []
            rows = parsed_rows[1:] if len(parsed_rows) > 1 else []

            return {
                "table_id": table_id,
                "document_id": document_id,
                "filename": filename,
                "pdf_page": physical_page_number,
                "caption": None,
                "headers": headers,
                "rows": rows,
                "bbox": list(bbox_pt_tl) if bbox_pt_tl else None,
                "coordinate_system": "pdf_pt_tl",
                "crop_image_path": str(crop_image_path),
                "raw_recognition_output": raw_items,
                "extraction_method": "chandra_table",
                "status": "success" if parsed_rows else "unresolved",
                "verification_status": "unverified" if parsed_rows else "unresolved",
                "error": None if parsed_rows else "no_table_html_parsed",
            }
        except Exception as exc:
            return {
                "table_id": table_id,
                "document_id": document_id,
                "filename": filename,
                "pdf_page": physical_page_number,
                "caption": None,
                "headers": [],
                "rows": [],
                "bbox": list(bbox_pt_tl) if bbox_pt_tl else None,
                "coordinate_system": "pdf_pt_tl",
                "crop_image_path": str(crop_image_path),
                "raw_recognition_output": [],
                "extraction_method": "chandra_table",
                "status": "failed",
                "verification_status": "unresolved",
                "error": str(exc),
            }
