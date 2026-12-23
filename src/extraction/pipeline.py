"""Phase 2 Content Detection and Multimodal Data Extraction Pipeline.

Supports:
- Page-level atomic checkpointing and resume (validated by file hash & config).
- Page-level OCR once per scanned page with bounding-box matching to regions.
- Standalone TableRecognitionPipelineV2 (no duplicate layout/OCR models).
- Two-pass chart processing (Pass A: layout/text/tables/chart crops; Pass B: PP-Chart2Table).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
try:
    import resource
except ImportError:
    resource = None  # Unix-only module; unavailable on Windows
import sys

# Match Apple Silicon M2 4 performance cores to avoid E-core oversubscription
os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageStat

from src.extraction.chandra_client import ChandraClient
from src.extraction.chart_extractor import ChartExtractor
from src.extraction.config import ChandraConfig
from src.extraction.coordinates import pdf_pt_tl_to_normalized
from src.extraction.extraction_router import ExtractionRouter, RouteDecision
from src.extraction.layout_detector import DetectedRegion, LayoutDetector
from src.extraction.ocr_extractor import OCRExtractor, match_ocr_blocks_to_bbox
from src.extraction.table_extractor import TableExtractor
from src.extraction.text_extractor import extract_native_text_in_bbox

PIPELINE_VERSION = "phase2_v2"


def _atomic_write_text(path: Path, content: str) -> None:
    """Write text atomically using a temporary file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def verify_phase1_artifacts(
    dataset_dir: Path,
    inspection_dir: Path,
) -> dict[str, Any]:
    """Verify Phase 1 hashes and inventory consistency before extraction."""
    doc_inv_path = inspection_dir / "document_inventory.json"
    page_inv_path = inspection_dir / "page_inventory.jsonl"

    if not doc_inv_path.exists() or not page_inv_path.exists():
        raise FileNotFoundError(
            f"Phase 1 inspection artifacts not found in {inspection_dir}"
        )

    docs = json.loads(doc_inv_path.read_text(encoding="utf-8"))
    pages = [
        json.loads(line)
        for line in page_inv_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    hash_mismatches: list[str] = []
    missing_files: list[str] = []
    for d in docs:
        pdf_path = dataset_dir / d["filename"]
        if not pdf_path.exists():
            missing_files.append(d["filename"])
            continue
        actual_hash = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
        if actual_hash != d["file_hash"]:
            hash_mismatches.append(d["filename"])

    doc_page_sum = sum((d.get("page_count") or 0) for d in docs if d.get("can_open"))
    counts_consistent = doc_page_sum == len(pages)

    return {
        "documents_count": len(docs),
        "pages_count": len(pages),
        "doc_page_sum": doc_page_sum,
        "counts_consistent": counts_consistent,
        "hash_mismatches": hash_mismatches,
        "missing_files": missing_files,
        "docs": docs,
        "pages": pages,
    }


def _crop_and_save(
    pil_img: Image.Image,
    bbox_px: list[float],
    save_path: Path,
) -> tuple[Path, tuple[float, float]]:
    """Crop a region from a rendered page PIL image and save it."""
    w, h = pil_img.size
    x0 = max(0, min(int(bbox_px[0]), w - 1))
    y0 = max(0, min(int(bbox_px[1]), h - 1))
    x1 = max(x0 + 1, min(int(bbox_px[2]), w))
    y1 = max(y0 + 1, min(int(bbox_px[3]), h))
    crop = pil_img.crop((x0, y0, x1, y1))
    save_path.parent.mkdir(parents=True, exist_ok=True)
    crop.save(save_path)
    return save_path, (float(x0), float(y0))


def _get_peak_rss_mb() -> float:
    """Return peak resident set size in MB (macOS reports bytes, Linux reports KB)."""
    if resource is None:
        return 0.0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(rss / (1024 * 1024), 2)
    return round(rss / 1024, 2)


class ExtractionPipeline:
    """Orchestrates Phase 2 layout detection and multimodal extraction."""

    def __init__(
        self,
        dataset_dir: Path,
        inspection_dir: Path,
        output_dir: Path,
        render_dpi: int = 150,
        max_chart_vlm: int | None = None,
        chandra_config: ChandraConfig | None = None,
        max_credits: float | None = None,
    ) -> None:
        self.dataset_dir = dataset_dir
        self.inspection_dir = inspection_dir
        self.output_dir = output_dir
        self.render_dpi = render_dpi
        self.max_chart_vlm = max_chart_vlm
        self.chandra_config = chandra_config or ChandraConfig.from_env()

        self.chandra_client = ChandraClient(
            config=self.chandra_config,
            cache_dir=self.output_dir / "metadata" / "chandra_cache",
        )
        self.chandra_client.max_credits = max_credits
        self.router = ExtractionRouter()
        self.layout_detector = LayoutDetector()
        self.ocr_extractor = OCRExtractor(client=self.chandra_client, lang="en")
        self.table_extractor = TableExtractor(client=self.chandra_client)
        self.chart_extractor = ChartExtractor(
            ocr_extractor=self.ocr_extractor,
            client=self.chandra_client,
        )

        self._ocr_calls = 0

    def _config_signature(self) -> dict[str, Any]:
        return {
            "render_dpi": self.render_dpi,
            "pipeline_version": PIPELINE_VERSION,
            "layout_model": "PP-DocLayout_plus-L",
            "ocr_provider": self.chandra_config.ocr_provider,
            "ocr_mode": self.chandra_config.ocr_mode,
            "table_mode": self.chandra_config.table_mode,
            "chart_mode": self.chandra_config.chart_mode,
        }

    def run(
        self,
        sample_pages: set[tuple[str, int]] | None = None,
        max_pages: int | None = None,
        resume: bool = True,
        pass_mode: str = "all",
    ) -> dict[str, Any]:
        """Execute Pass A and/or Pass B with page-level checkpointing and resume."""
        start_time = time.perf_counter()
        self._ocr_calls = 0
        verification = verify_phase1_artifacts(self.dataset_dir, self.inspection_dir)

        docs = verification["docs"]
        doc_hash_map = {d["document_id"]: d["file_hash"] for d in docs}
        all_pages = verification["pages"]

        if sample_pages is not None:
            target_pages = [
                p for p in all_pages
                if (p["filename"], p["physical_page_number"]) in sample_pages
            ]
        else:
            target_pages = list(all_pages)

        if max_pages is not None:
            target_pages = target_pages[:max_pages]

        text_dir = self.output_dir / "text"
        tables_dir = self.output_dir / "tables"
        charts_dir = self.output_dir / "charts"
        images_dir = self.output_dir / "images"
        meta_dir = self.output_dir / "metadata"
        ckpt_dir = meta_dir / "checkpoints"
        for d in (text_dir, tables_dir, charts_dir, images_dir, meta_dir, ckpt_dir):
            d.mkdir(parents=True, exist_ok=True)

        errors: list[str] = []
        resumed_pages = 0
        cfg_sig = self._config_signature()

        if pass_mode in ("all", "pass_a"):
            pages_by_file: dict[str, list[dict[str, Any]]] = {}
            for p in target_pages:
                pages_by_file.setdefault(p["filename"], []).append(p)

            with tempfile.TemporaryDirectory(prefix="p2_render_") as tmp_dir_str:
                tmp_dir = Path(tmp_dir_str)

                for filename, file_pages in pages_by_file.items():
                    pdf_path = self.dataset_dir / filename
                    if not pdf_path.exists():
                        errors.append(f"Missing PDF file: {pdf_path}")
                        continue

                    # Filter out pages that already have valid checkpoints when resuming
                    pages_to_run: list[dict[str, Any]] = []
                    for page_meta in file_pages:
                        doc_id = page_meta["document_id"]
                        page_num = int(page_meta["physical_page_number"])
                        ckpt_path = ckpt_dir / f"{doc_id}_p{page_num:04d}.json"
                        if resume and self._is_valid_checkpoint(
                            ckpt_path, doc_hash_map.get(doc_id, ""), cfg_sig
                        ):
                            resumed_pages += 1
                            continue
                        pages_to_run.append(page_meta)

                    if not pages_to_run:
                        continue

                    pdfium_doc: pdfium.PdfDocument | None = None
                    plumber_doc: Any = None
                    try:
                        pdfium_doc = pdfium.PdfDocument(str(pdf_path))
                        plumber_doc = pdfplumber.open(str(pdf_path))

                        for page_meta in pages_to_run:
                            page_num = int(page_meta["physical_page_number"])
                            doc_id = page_meta["document_id"]
                            ckpt_path = ckpt_dir / f"{doc_id}_p{page_num:04d}.json"

                            try:
                                page_evs, page_regs, page_status, correction = self._process_page(
                                    pdfium_doc=pdfium_doc,
                                    plumber_doc=plumber_doc,
                                    page_meta=page_meta,
                                    tmp_dir=tmp_dir,
                                    tables_dir=tables_dir,
                                    charts_dir=charts_dir,
                                    images_dir=images_dir,
                                )
                                ckpt_payload = {
                                    "document_id": doc_id,
                                    "filename": filename,
                                    "physical_page_number": page_num,
                                    "file_hash": doc_hash_map.get(doc_id, ""),
                                    "config_signature": cfg_sig,
                                    "page_status": page_status,
                                    "correction": correction,
                                    "evidence_records": page_evs,
                                    "layout_regions": page_regs,
                                }
                                _atomic_write_text(ckpt_path, json.dumps(ckpt_payload, indent=2))
                            except Exception as exc:
                                errors.append(f"{filename} p.{page_num}: {exc}")
                                if "Credit budget limit reached" in str(exc) or "quota" in str(exc).lower():
                                    print(f"[Pass A] Stopping safely: {exc}", flush=True)
                                    break

                            done_now = resumed_pages + sum(
                                1 for p in target_pages
                                if (ckpt_dir / f"{p['document_id']}_p{int(p['physical_page_number']):04d}.json").exists()
                            )
                            if page_num == file_pages[-1]["physical_page_number"] or (page_num % 25 == 0):
                                elapsed_now = max(0.001, time.perf_counter() - start_time)
                                rem_now = max(0, len(target_pages) - done_now)
                                newly_done = max(0, done_now - resumed_pages)
                                ppm = round((newly_done / elapsed_now) * 60.0, 2)
                                eta_s = round((rem_now / (newly_done / elapsed_now)), 1) if newly_done > 0 else None
                                print(
                                    f"[Pass A] {filename} p.{page_num} | "
                                    f"completed={done_now}/{len(target_pages)} remaining={rem_now} "
                                    f"resumed={resumed_pages} throughput={ppm}pg/min eta={eta_s}s "
                                    f"errors={len(errors)} elapsed={round(elapsed_now, 1)}s",
                                    flush=True,
                                )

                    except Exception as exc:
                        errors.append(f"Failed opening {filename}: {exc}")
                    finally:
                        if plumber_doc is not None:
                            plumber_doc.close()
                        if pdfium_doc is not None:
                            pdfium_doc.close()
                    if any("Credit budget limit reached" in e for e in errors):
                        break

        # Pass B: process pending charts with PP-Chart2Table and update checkpoints atomically
        pass_b_processed = 0
        if pass_mode in ("all", "pass_b"):
            pass_b_processed = self._run_pass_b(
                charts_dir=charts_dir,
                ckpt_dir=ckpt_dir,
                errors=errors,
            )

        # Compile final duplicate-free outputs from all completed page checkpoints
        return self._compile_outputs(
            docs=docs,
            target_pages=target_pages,
            ckpt_dir=ckpt_dir,
            text_dir=text_dir,
            meta_dir=meta_dir,
            verification=verification,
            resumed_pages=resumed_pages,
            pass_b_processed=pass_b_processed,
            errors=errors,
            start_time=start_time,
        )

    def _is_valid_checkpoint(
        self,
        ckpt_path: Path,
        expected_hash: str,
        expected_cfg: dict[str, Any],
    ) -> bool:
        """Validate a page checkpoint against document hash and config signature.

        Preserves valid historical phase2_v2 checkpoints (matching file_hash and render_dpi)
        alongside new Chandra checkpoints.
        """
        if not ckpt_path.exists():
            return False
        try:
            data = json.loads(ckpt_path.read_text(encoding="utf-8"))
            if data.get("file_hash") != expected_hash:
                return False
            if "evidence_records" not in data or "page_status" not in data:
                return False
            saved_cfg = data.get("config_signature") or {}
            if saved_cfg == expected_cfg:
                return True
            # Backward-compatible preservation of valid historical phase2_v2 checkpoints
            return (
                saved_cfg.get("pipeline_version") == PIPELINE_VERSION
                and saved_cfg.get("render_dpi") == expected_cfg.get("render_dpi")
                and saved_cfg.get("layout_model") == expected_cfg.get("layout_model")
            )
        except Exception:
            return False

    def _run_pass_b(
        self,
        charts_dir: Path,
        ckpt_dir: Path,
        errors: list[str],
    ) -> int:
        """Pass B: run PP-Chart2Table on pending chart JSONs and update checkpoints."""
        processed = 0
        chart_files = sorted(charts_dir.glob("*.json"))
        pending_files = []
        for cp in chart_files:
            try:
                if json.loads(cp.read_text(encoding="utf-8")).get("status") == "pending_chart_vlm":
                    pending_files.append(cp)
            except Exception:
                continue

        total_pending = len(pending_files)
        if self.max_chart_vlm is not None:
            pending_files = pending_files[: self.max_chart_vlm]

        pass_b_start = time.perf_counter()
        workers = max(1, self.chandra_config.max_concurrent_requests)

        def _process_one(chart_path: Path) -> tuple[Path, dict[str, Any]]:
            chart_data = json.loads(chart_path.read_text(encoding="utf-8"))
            updated = self.chart_extractor.resolve_pending_chart(chart_data)
            return chart_path, updated

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_process_one, cp): cp for cp in pending_files}
            for fut in as_completed(futures):
                cp = futures[fut]
                try:
                    chart_path, updated = fut.result()
                except Exception as exc:
                    errors.append(f"Pass B error {cp.name}: {exc}")
                    continue

                _atomic_write_text(chart_path, json.dumps(updated, indent=2))
                processed += 1
                elapsed_b = round(time.perf_counter() - pass_b_start, 1)
                print(
                    f"[Pass B] {chart_path.name} status={updated['status']} | "
                    f"completed={processed}/{total_pending} remaining={total_pending - processed} "
                    f"errors={len(errors)} elapsed={elapsed_b}s",
                    flush=True,
                )

                # Update the corresponding page checkpoint immediately
                doc_id = updated["document_id"]
                page_num = int(updated["pdf_page"])
                chart_id = updated["chart_id"]
                ckpt_path = ckpt_dir / f"{doc_id}_p{page_num:04d}.json"
                if ckpt_path.exists():
                    try:
                        ckpt = json.loads(ckpt_path.read_text(encoding="utf-8"))
                        for ev in ckpt.get("evidence_records", []):
                            if ev.get("parent_region_id") == chart_id:
                                ev["extraction_method"] = updated["extraction_method"]
                                ev["extraction_status"] = updated["status"]
                                ev["verification_status"] = updated["verification_status"]
                                ev["error_details"] = updated.get("error")
                                if updated["status"] == "success":
                                    ev["fallback_method"] = None
                        _atomic_write_text(ckpt_path, json.dumps(ckpt, indent=2))
                    except Exception as exc:
                        errors.append(f"Pass B checkpoint update error {ckpt_path.name}: {exc}")

        return processed

    def _compile_outputs(
        self,
        docs: list[dict[str, Any]],
        target_pages: list[dict[str, Any]],
        ckpt_dir: Path,
        text_dir: Path,
        meta_dir: Path,
        verification: dict[str, Any],
        resumed_pages: int,
        pass_b_processed: int,
        errors: list[str],
        start_time: float,
    ) -> dict[str, Any]:
        """Compile duplicate-free JSONL, text files, and summary from checkpoints."""
        evidence_records: list[dict[str, Any]] = []
        layout_regions: list[dict[str, Any]] = []
        phase1_corrections: list[dict[str, Any]] = []
        doc_text_buffers: dict[str, list[str]] = {}
        seen_evidence_ids: set[str] = set()

        stats = Counter()
        doc_stats: dict[str, Counter] = {}
        pages_by_file: set[str] = set()

        for page_meta in target_pages:
            doc_id = page_meta["document_id"]
            filename = page_meta["filename"]
            page_num = int(page_meta["physical_page_number"])
            pages_by_file.add(filename)
            d_counter = doc_stats.setdefault(filename, Counter())

            ckpt_path = ckpt_dir / f"{doc_id}_p{page_num:04d}.json"
            if not ckpt_path.exists():
                stats["failed_pages"] += 1
                continue

            ckpt = json.loads(ckpt_path.read_text(encoding="utf-8"))
            stats["total_pages_processed"] += 1
            d_counter["pages_processed"] += 1

            if ckpt.get("correction"):
                phase1_corrections.append(ckpt["correction"])

            layout_regions.extend(ckpt.get("layout_regions", []))

            page_status = ckpt.get("page_status", "failed")
            if page_status == "verified_blank":
                stats["verified_blank_pages"] += 1
            elif page_status == "success":
                stats["successfully_extracted_pages"] += 1
            elif page_status == "partial":
                stats["partially_extracted_pages"] += 1
            else:
                stats["failed_pages"] += 1

            for ev in ckpt.get("evidence_records", []):
                ev_id = ev["evidence_id"]
                if ev_id in seen_evidence_ids:
                    continue
                seen_evidence_ids.add(ev_id)
                evidence_records.append(ev)

                ctype = ev["content_type"]
                method = ev["extraction_method"]
                status = ev["extraction_status"]

                if method == "pdfium_text" and status == "success":
                    stats["native_text_regions_extracted"] += 1
                    d_counter["native_text_regions"] += 1
                elif method in (
                    "paddleocr",
                    "paddleocr_page_cached",
                    "chandra_ocr",
                    "chandra_ocr_page_cached",
                ) and status == "success":
                    stats["ocr_regions_extracted"] += 1
                    d_counter["ocr_regions"] += 1

                if ctype == "table":
                    stats["tables_detected"] += 1
                    d_counter["tables_detected"] += 1
                    if status == "success":
                        stats["successfully_parsed_tables"] += 1
                    else:
                        stats["unresolved_tables"] += 1
                elif ctype == "chart":
                    stats["charts_detected"] += 1
                    d_counter["charts_detected"] += 1
                    if status == "success":
                        stats["successfully_parsed_charts"] += 1
                    else:
                        stats["unresolved_charts"] += 1

                if ev.get("bbox") is not None:
                    stats["regions_with_reliable_coordinates"] += 1

                txt_val = ev.get("extracted_content")
                if txt_val and isinstance(txt_val, str) and txt_val.strip():
                    doc_text_buffers.setdefault(doc_id, []).append(
                        f"[Page {page_num} | {ev_id} | {ctype}]\n{txt_val.strip()}"
                    )

        for doc_id, chunks in doc_text_buffers.items():
            (text_dir / f"{doc_id}.txt").write_text(
                "\n\n".join(chunks) + "\n", encoding="utf-8"
            )

        with (meta_dir / "evidence_records.jsonl").open("w", encoding="utf-8") as fh:
            for ev in evidence_records:
                fh.write(json.dumps(ev) + "\n")

        with (meta_dir / "layout_regions.jsonl").open("w", encoding="utf-8") as fh:
            for reg in layout_regions:
                fh.write(json.dumps(reg) + "\n")

        phase1_report = {
            "hash_mismatches": verification["hash_mismatches"],
            "missing_files": verification["missing_files"],
            "counts_consistent": verification["counts_consistent"],
            "doc_page_sum": verification["doc_page_sum"],
            "pages_count": verification["pages_count"],
            "corrections": phase1_corrections,
        }
        (meta_dir / "phase1_verification.json").write_text(
            json.dumps(phase1_report, indent=2), encoding="utf-8"
        )

        elapsed = round(time.perf_counter() - start_time, 3)
        summary: dict[str, Any] = {
            "ocr_provider": self.chandra_config.ocr_provider,
            "total_documents_discovered": len(docs),
            "documents_processed": len(pages_by_file),
            "total_pages_processed": stats["total_pages_processed"],
            "resumed_pages_reused": resumed_pages,
            "successfully_extracted_pages": stats["successfully_extracted_pages"],
            "partially_extracted_pages": stats["partially_extracted_pages"],
            "failed_pages": stats["failed_pages"],
            "verified_blank_pages": stats["verified_blank_pages"],
            "native_text_regions_extracted": stats["native_text_regions_extracted"],
            "ocr_regions_extracted": stats["ocr_regions_extracted"],
            "ocr_model_calls": self._ocr_calls,
            "pass_b_charts_processed": pass_b_processed,
            "tables_detected": stats["tables_detected"],
            "successfully_parsed_tables": stats["successfully_parsed_tables"],
            "charts_detected": stats["charts_detected"],
            "successfully_parsed_charts": stats["successfully_parsed_charts"],
            "unresolved_charts_and_tables": (
                stats["unresolved_tables"] + stats["unresolved_charts"]
            ),
            "unresolved_tables": stats["unresolved_tables"],
            "unresolved_charts": stats["unresolved_charts"],
            "saved_evidence_records": len(evidence_records),
            "regions_with_reliable_coordinates": stats["regions_with_reliable_coordinates"],
            "total_extraction_execution_time_seconds": elapsed,
            "peak_memory_rss_mb": _get_peak_rss_mb(),
            "chandra_api_stats": {
                **dict(self.chandra_client.stats),
                "total_api_seconds": round(self.chandra_client.total_api_seconds, 3),
                "estimated_credits_used": round(self.chandra_client.credits_used, 2),
                "max_credits_budget": self.chandra_client.max_credits,
                "actual_cost_cents": round(self.chandra_client.actual_cost_cents, 3),
            },
            "document_breakdown": {fn: dict(cnt) for fn, cnt in sorted(doc_stats.items())},
            "errors": errors,
        }
        (self.output_dir / "extraction_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        return summary

    def _process_page(
        self,
        pdfium_doc: pdfium.PdfDocument,
        plumber_doc: Any,
        page_meta: dict[str, Any],
        tmp_dir: Path,
        tables_dir: Path,
        charts_dir: Path,
        images_dir: Path,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str, dict[str, Any] | None]:
        """Process a single PDF page according to its content and Phase 1 signals."""
        page_num = int(page_meta["physical_page_number"])
        page_idx = page_num - 1
        doc_id = page_meta["document_id"]
        filename = page_meta["filename"]
        prelim_type = page_meta["preliminary_page_type"]
        page_has_native = bool(page_meta.get("native_text_available", False))
        rotation = int(page_meta.get("rotation", 0))

        pdfium_page = pdfium_doc[page_idx]
        plumber_page = plumber_doc.pages[page_idx]
        page_w, page_h = pdfium_page.get_size()
        page_w = float(page_w)
        page_h = float(page_h)

        correction: dict[str, Any] | None = None

        try:
            # 1. Verify Blank pages visually
            if prelim_type == "Blank":
                pil_check = pdfium_page.render(scale=1.0).to_pil().convert("L")
                stat = ImageStat.Stat(pil_check)
                if stat.stddev[0] == 0.0:
                    return [], [], "verified_blank", None
                correction = {
                    "document_id": doc_id,
                    "filename": filename,
                    "physical_page_number": page_num,
                    "phase1_type": "Blank",
                    "corrected_type": "Likely scanned",
                    "evidence": f"visual_render_non_blank_stddev:{stat.stddev[0]:.4f}",
                }
                prelim_type = "Likely scanned"

            # 2. Native-first fast path for Mixed content pages with NO images, NO table/chart candidates,
            #    and NO pdfplumber tables or vector chart curves (verified decorative vector lines only)
            if (
                prelim_type == "Mixed content"
                and page_has_native
                and not page_meta.get("image_object_present", False)
                and not page_meta.get("observable_content_indicators", {}).get("table_candidate", False)
                and not page_meta.get("observable_content_indicators", {}).get("chart_candidate", False)
                and len(plumber_page.curves or []) <= 2
                and len(plumber_page.find_tables() or []) == 0
            ):
                prelim_type = "Native text"

            # 3. Ordinary Native text pages (no layout/OCR needed)
            if prelim_type == "Native text":
                native_res = extract_native_text_in_bbox(pdfium_page, None, page_w, page_h)
                ev_id = f"ev_{doc_id}_p{page_num:04d}_r001"
                bbox = native_res["bbox_pt_tl"]
                ev = {
                    "evidence_id": ev_id,
                    "parent_region_id": None,
                    "document_id": doc_id,
                    "filename": filename,
                    "physical_page_number": page_num,
                    "printed_page_number": None,
                    "content_type": "text_block",
                    "raw_model_label": "native_text_page",
                    "extracted_content": native_res["text"],
                    "content_file_path": None,
                    "visual_asset_path": None,
                    "bbox": bbox,
                    "bbox_normalized": pdf_pt_tl_to_normalized(bbox, page_w, page_h),
                    "coordinate_system": "pdf_pt_tl",
                    "page_width": round(page_w, 2),
                    "page_height": round(page_h, 2),
                    "page_rotation": rotation,
                    "extraction_method": "pdfium_text",
                    "fallback_method": None,
                    "primary_attempt_error": None,
                    "extraction_status": native_res["status"],
                    "verification_status": "unverified",
                    "confidence": None,
                    "error_details": None,
                }
                return [ev], [], "success", correction

            # 4. Scanned, Mixed content, or Unknown pages: render and run layout detection
            scale = self.render_dpi / 72.0
            pil_img = pdfium_page.render(scale=scale).to_pil()
            if ImageStat.Stat(pil_img.convert("L")).stddev[0] == 0.0:
                return [], [], "verified_blank", {
                    "document_id": doc_id,
                    "filename": filename,
                    "physical_page_number": page_num,
                    "phase1_type": prelim_type,
                    "corrected_type": "Blank",
                    "evidence": "visual_render_blank_stddev:0.0000",
                }
            img_w, img_h = pil_img.size
            render_path = tmp_dir / f"{doc_id}_p{page_num:04d}.png"
            pil_img.save(render_path)

            regions = self.layout_detector.detect_regions(
                image_path=render_path,
                img_width=img_w,
                img_height=img_h,
                page_width_pt=page_w,
                page_height_pt=page_h,
                document_id=doc_id,
                filename=filename,
                physical_page_number=page_num,
            )

            if not regions:
                regions = [
                    DetectedRegion(
                        region_id=f"{doc_id}_p{page_num:04d}_r001",
                        document_id=doc_id,
                        filename=filename,
                        physical_page_number=page_num,
                        raw_label="full_page_fallback",
                        content_type="text_block",
                        bbox_px=[0.0, 0.0, float(img_w), float(img_h)],
                        bbox_pt_tl=[0.0, 0.0, round(page_w, 2), round(page_h, 2)],
                        bbox_norm=[0.0, 0.0, 1.0, 1.0],
                        coordinate_system="pdf_pt_tl",
                        page_dimensions={"width": round(page_w, 2), "height": round(page_h, 2)},
                        reading_order=1,
                        detection_method="full_page_fallback",
                        confidence=None,
                        verification_status="unverified",
                    )
                ]

            # Pre-probe native text & route decisions so we know if page-level OCR is needed
            region_probes: list[tuple[DetectedRegion, str, RouteDecision]] = []
            needs_page_ocr = False
            for reg in regions:
                native_text_probe = ""
                region_has_native = False
                if page_has_native and reg.bbox_pt_tl is not None:
                    probe = extract_native_text_in_bbox(pdfium_page, reg.bbox_pt_tl, page_w, page_h)
                    native_text_probe = probe["text"]
                    region_has_native = probe["char_count"] > 0
                decision = self.router.route(
                    content_type=reg.content_type,
                    page_has_native_text=page_has_native,
                    region_has_native_text=region_has_native,
                )
                if decision.primary_method == "paddleocr":
                    needs_page_ocr = True
                region_probes.append((reg, native_text_probe, decision))

            # Run OCR ONCE per scanned/image-text page and match blocks to regions
            page_ocr_blocks: list[dict[str, Any]] = []
            used_ocr_block_ids: set[str] = set()
            if needs_page_ocr:
                self._ocr_calls += 1
                page_ocr_res = self.ocr_extractor.extract_from_image(
                    image_path=render_path,
                    region_id=f"{doc_id}_p{page_num:04d}",
                    filename=filename,
                    physical_page_number=page_num,
                    img_width=img_w,
                    img_height=img_h,
                    page_width_pt=page_w,
                    page_height_pt=page_h,
                )
                page_ocr_blocks = page_ocr_res.get("blocks", [])

            page_evs: list[dict[str, Any]] = []
            page_regs = [r.__dict__ for r in regions]
            had_failure = False
            had_success = False

            for reg, native_text_probe, decision in region_probes:
                ev = self._extract_region(
                    reg=reg,
                    decision=decision,
                    native_text_probe=native_text_probe,
                    page_ocr_blocks=page_ocr_blocks,
                    used_ocr_block_ids=used_ocr_block_ids,
                    pdfium_page=pdfium_page,
                    plumber_page=plumber_page,
                    pil_img=pil_img,
                    img_w=img_w,
                    img_h=img_h,
                    page_w=page_w,
                    page_h=page_h,
                    rotation=rotation,
                    tmp_dir=tmp_dir,
                    tables_dir=tables_dir,
                    charts_dir=charts_dir,
                    images_dir=images_dir,
                )
                page_evs.append(ev)
                if ev["extraction_status"] in ("success", "skipped", "pending_chart_vlm"):
                    had_success = True
                else:
                    had_failure = True

            if had_success and not had_failure:
                p_status = "success"
            elif had_success and had_failure:
                p_status = "partial"
            else:
                p_status = "failed"

            return page_evs, page_regs, p_status, correction
        finally:
            pdfium_page.close()

    def _extract_region(
        self,
        reg: DetectedRegion,
        decision: RouteDecision,
        native_text_probe: str,
        page_ocr_blocks: list[dict[str, Any]],
        used_ocr_block_ids: set[str],
        pdfium_page: pdfium.PdfPage,
        plumber_page: Any,
        pil_img: Image.Image,
        img_w: int,
        img_h: int,
        page_w: float,
        page_h: float,
        rotation: int,
        tmp_dir: Path,
        tables_dir: Path,
        charts_dir: Path,
        images_dir: Path,
    ) -> dict[str, Any]:
        """Extract a single detected region using precomputed route & page OCR cache."""
        ev_id = f"ev_{reg.region_id}"
        method_used = decision.primary_method
        fallback_used: str | None = None
        primary_err: str | None = None
        extracted_content: str | None = None
        content_file_path: str | None = None
        visual_asset_path: str | None = None
        status = "failed"
        v_status = "unverified"
        confidence = reg.confidence
        err_details: str | None = None

        if decision.primary_method == "skip_blank":
            status = "skipped"
            v_status = "verified"

        elif decision.primary_method == "record_unknown":
            status = "unresolved"
            v_status = "needs_review"

        elif decision.primary_method == "preserve_image":
            img_path = images_dir / f"{reg.region_id}.png"
            _crop_and_save(pil_img, reg.bbox_px, img_path)
            visual_asset_path = str(img_path)
            status = "success"

        elif decision.primary_method == "pdfium_text":
            if native_text_probe.strip():
                extracted_content = native_text_probe
                status = "success"
            elif decision.fallback_method == "paddleocr":
                primary_err = "empty_native_text_in_region"
                fallback_used = "paddleocr"
                method_used = "paddleocr"
                crop_path, origin = _crop_and_save(
                    pil_img, reg.bbox_px, tmp_dir / f"{reg.region_id}_ocr.png"
                )
                self._ocr_calls += 1
                ocr_res = self.ocr_extractor.extract_from_image(
                    image_path=crop_path,
                    region_id=reg.region_id,
                    filename=reg.filename,
                    physical_page_number=reg.physical_page_number,
                    img_width=img_w,
                    img_height=img_h,
                    page_width_pt=page_w,
                    page_height_pt=page_h,
                    crop_origin_px=origin,
                )
                extracted_content = ocr_res["text"]
                confidence = ocr_res.get("avg_confidence")
                method_used = ocr_res.get("extraction_method", "chandra_ocr")
                status = ocr_res["status"]
                if status != "success":
                    err_details = "ocr_returned_empty"
                    v_status = "needs_review"

        elif decision.primary_method == "paddleocr":
            matched = match_ocr_blocks_to_bbox(
                page_ocr_blocks, reg.bbox_pt_tl, used_ocr_block_ids
            )
            if matched["status"] == "success":
                extracted_content = matched["text"]
                confidence = matched.get("avg_confidence")
                method_used = matched.get("extraction_method", "chandra_ocr_page_cached")
                status = "success"
            else:
                # Targeted region-level OCR fallback when page-level OCR missed region
                crop_path, origin = _crop_and_save(
                    pil_img, reg.bbox_px, tmp_dir / f"{reg.region_id}_ocr.png"
                )
                self._ocr_calls += 1
                ocr_res = self.ocr_extractor.extract_from_image(
                    image_path=crop_path,
                    region_id=reg.region_id,
                    filename=reg.filename,
                    physical_page_number=reg.physical_page_number,
                    img_width=img_w,
                    img_height=img_h,
                    page_width_pt=page_w,
                    page_height_pt=page_h,
                    crop_origin_px=origin,
                )
                extracted_content = ocr_res["text"]
                confidence = ocr_res.get("avg_confidence")
                method_used = ocr_res.get("extraction_method", "chandra_ocr")
                status = ocr_res["status"]
                if status != "success":
                    err_details = "ocr_returned_empty"
                    v_status = "needs_review"

        elif decision.primary_method == "pdfplumber_table":
            tbl_res = self.table_extractor.extract_native_table(
                plumber_page=plumber_page,
                table_id=reg.region_id,
                document_id=reg.document_id,
                filename=reg.filename,
                physical_page_number=reg.physical_page_number,
                bbox_pt_tl=reg.bbox_pt_tl,
                page_width_pt=page_w,
                page_height_pt=page_h,
            )
            if tbl_res["status"] == "success":
                tbl_json_path = tables_dir / f"{reg.region_id}.json"
                _atomic_write_text(tbl_json_path, json.dumps(tbl_res, indent=2))
                content_file_path = str(tbl_json_path)
                status = "success"
            elif decision.fallback_method == "pp_structure_table":
                primary_err = tbl_res.get("error") or f"pdfplumber_status:{tbl_res['status']}"
                fallback_used = "pp_structure_table"
                method_used = "pp_structure_table"
                crop_path = images_dir / f"{reg.region_id}_table.png"
                _crop_and_save(pil_img, reg.bbox_px, crop_path)
                visual_asset_path = str(crop_path)
                pp_res = self.table_extractor.extract_scanned_table(
                    crop_image_path=crop_path,
                    table_id=reg.region_id,
                    document_id=reg.document_id,
                    filename=reg.filename,
                    physical_page_number=reg.physical_page_number,
                    bbox_pt_tl=reg.bbox_pt_tl,
                )
                pp_res["primary_attempt_method"] = "pdfplumber_table"
                pp_res["primary_attempt_error"] = primary_err
                tbl_json_path = tables_dir / f"{reg.region_id}.json"
                _atomic_write_text(tbl_json_path, json.dumps(pp_res, indent=2))
                content_file_path = str(tbl_json_path)
                status = pp_res["status"]
                v_status = pp_res["verification_status"]
                err_details = pp_res.get("error")

        elif decision.primary_method == "pp_structure_table":
            crop_path = images_dir / f"{reg.region_id}_table.png"
            _crop_and_save(pil_img, reg.bbox_px, crop_path)
            visual_asset_path = str(crop_path)
            pp_res = self.table_extractor.extract_scanned_table(
                crop_image_path=crop_path,
                table_id=reg.region_id,
                document_id=reg.document_id,
                filename=reg.filename,
                physical_page_number=reg.physical_page_number,
                bbox_pt_tl=reg.bbox_pt_tl,
            )
            tbl_json_path = tables_dir / f"{reg.region_id}.json"
            _atomic_write_text(tbl_json_path, json.dumps(pp_res, indent=2))
            content_file_path = str(tbl_json_path)
            status = pp_res["status"]
            v_status = pp_res["verification_status"]
            err_details = pp_res.get("error")

        elif decision.primary_method == "pp_chart2table":
            # Pass A: crop chart, preserve native/OCR text, and mark pending for Pass B
            crop_path, origin = _crop_and_save(
                pil_img, reg.bbox_px, charts_dir / f"{reg.region_id}.png"
            )
            visual_asset_path = str(crop_path)
            chart_res = self.chart_extractor.extract_chart(
                crop_image_path=crop_path,
                chart_id=reg.region_id,
                document_id=reg.document_id,
                filename=reg.filename,
                physical_page_number=reg.physical_page_number,
                bbox_pt_tl=reg.bbox_pt_tl,
                img_width=img_w,
                img_height=img_h,
                page_width_pt=page_w,
                page_height_pt=page_h,
                crop_origin_px=origin,
                native_text_in_region=native_text_probe,
                use_vlm=False,
                plumber_page=plumber_page,
                pdfium_page=pdfium_page,
            )
            chart_json_path = charts_dir / f"{reg.region_id}.json"
            _atomic_write_text(chart_json_path, json.dumps(chart_res, indent=2))
            content_file_path = str(chart_json_path)
            method_used = chart_res["extraction_method"]
            if method_used != "level1_native_vector":
                self._ocr_calls += 1
            fallback_used = method_used if method_used != "level1_native_vector" else None
            status = chart_res["status"]
            v_status = chart_res["verification_status"]
            err_details = chart_res.get("error")

        return {
            "evidence_id": ev_id,
            "parent_region_id": reg.region_id,
            "document_id": reg.document_id,
            "filename": reg.filename,
            "physical_page_number": reg.physical_page_number,
            "printed_page_number": None,
            "content_type": reg.content_type,
            "raw_model_label": reg.raw_label,
            "extracted_content": extracted_content,
            "content_file_path": content_file_path,
            "visual_asset_path": visual_asset_path,
            "bbox": reg.bbox_pt_tl,
            "bbox_normalized": reg.bbox_norm,
            "coordinate_system": "pdf_pt_tl",
            "page_width": round(page_w, 2),
            "page_height": round(page_h, 2),
            "page_rotation": rotation,
            "extraction_method": method_used,
            "fallback_method": fallback_used,
            "primary_attempt_error": primary_err,
            "extraction_status": status,
            "verification_status": v_status,
            "confidence": confidence,
            "error_details": err_details,
        }


def main() -> None:
    """CLI entry point for Phase 2 extraction pipeline."""
    parser = argparse.ArgumentParser(description="Phase 2 Multimodal Extraction Pipeline")
    parser.add_argument("--input-dir", type=Path, default=Path("Data"))
    parser.add_argument("--inspection-dir", type=Path, default=Path("data/inspection"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/extracted"))
    parser.add_argument("--render-dpi", type=int, default=150)
    parser.add_argument("--max-pages", type=int, default=None)
    parser.add_argument("--max-chart-vlm", type=int, default=None)
    parser.add_argument("--max-credits", type=float, default=None)
    parser.add_argument(
        "--pass-mode",
        choices=("all", "pass_a", "pass_b"),
        default="all",
        help="Run Pass A (layout/text/tables/chart crops), Pass B (PP-Chart2Table), or both",
    )
    parser.add_argument("--no-resume", action="store_true", help="Ignore existing checkpoints")
    args = parser.parse_args()

    pipeline = ExtractionPipeline(
        dataset_dir=args.input_dir,
        inspection_dir=args.inspection_dir,
        output_dir=args.output_dir,
        render_dpi=args.render_dpi,
        max_chart_vlm=args.max_chart_vlm,
        max_credits=args.max_credits,
    )
    summary = pipeline.run(
        max_pages=args.max_pages,
        resume=not args.no_resume,
        pass_mode=args.pass_mode,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
