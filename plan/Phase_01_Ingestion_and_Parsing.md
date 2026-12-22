# Phase 1 of 10 — Ingestion and parsing

**CIT PS03 · Adaptive Multimodal RAG · Antigravity development guide**

**Deliverable:** A local inventory of the original PDFs, physical pages and detected regions. Every region must carry a source location and a route into Phase 2. Use the selected 10-stage architecture. This replaces the earlier inspection-only Phase 1 scope.

**Pipeline:** Government PDFs → document identity and edition → PDFium page analysis → Docling Layout Heron → region classification → validation → Phase 2 handoff.

Start with Prompt A at the end. If the existing extraction code already detects layout, reuse compatible results. Do not run a second detector over all 1,020 pages by default.

## Scope and constraints

- Use the existing Apple Silicon environment. Start on CPU with one page per inference. Earlier M2 tests favored batch size 1 for the tested layout implementation. Verify the actual backend before applying that result to Heron.
- Keep original PDFs, completed checkpoints and extraction outputs read-only. Stage new results separately. Do not interrupt a running Pass A or Pass B.
- Use local files only. Keep model names and versions explicit. The intended detector is Docling Layout Heron ONNX. If the installed detector differs, identify it and request a decision before changing it. Do not describe existing Paddle layout results as Heron predictions.
- This phase includes native text, coordinates, page rendering and layout. Leave OCR, table reconstruction, chart interpretation and the L1/L2/L3 extraction cascade to Phase 2. No Chandra API, Groq, database, embedding, chunking or retrieval calls.
- Keep the diagram's checkpointing and model caching in their existing stages. Read compatible artifacts where useful. Phase 1 only needs safe output publication and lightweight timing/error logs.

## 1.1 — Audit and discover the reports

1. Inspect README, dependencies, existing inspection code, layout adapters, tests and downstream consumers. Record the current Python version, architecture and available providers.
2. Locate the configured input directory, normally Data/. Enumerate regular PDF files recursively in deterministic relative-path order. Exclude generated output, question files and answer keys.
3. Record the exact original filename, relative path, file size and streaming SHA-256 hash. Preserve existing document IDs. If none exist, generate stable IDs from relative paths. Keep a separate digest to detect changed files.
4. Identify document family and publication edition from reliable metadata or the filename. Store the source of that inference. Leave ambiguous editions null. Preserve ORGANIZER-MODIFIED in the filename.
5. Group identical hashes while retaining all source paths. Never discard a distinct report edition based on similar titles.

**Evaluation:** Compare discovered sources with the inventory. Confirm that no file was modified and no source has two IDs.

**Acceptance:** Every source has one record and a unique ID. For the original snapshot, expect 10 readable PDFs with the following page counts. Investigate any mismatch without changing the measured result.

| Original filename | Pages |
|---|---:|
| annexure_scanned.pdf | 20 |
| cag_report08_vivad_se_vishwas_p1-150.pdf | 150 |
| cag_report32_unexplained_transactions.pdf | 140 |
| cag_sikkim_state_finances_2024-25.pdf | 147 |
| es2023-24_money_prices.pdf | 66 |
| es2023-24_state_economy_external.pdf | 88 |
| es2024-25_money_prices_ORGANIZER-MODIFIED.pdf | 60 |
| es2024-25_state_economy_external.pdf | 72 |
| kerala_budget_in_brief_2026-27.pdf | 138 |
| kerala_budget_speech_2026-27.pdf | 139 |
| **Total** | **1,020** |

## 1.2 — Analyze physical pages with PDFium

- Open each document independently. Record corrupt, locked or inaccessible inputs and continue with healthy files.
- Process one page at a time. Record zero-based page index, one-based physical PDF page, optional printed label, width, height, rotation and crop box. Retain the physical page for citations.
- Collect native text, source character ranges and available word or block boxes. Preserve raw punctuation and numerical formatting. Distinguish empty text from failed extraction.
- Record text length and raster/vector signals where available. Fewer than 50 stripped characters is a low-text warning only. A blank divider may have few characters. A page containing a chart may have extensive native text.
- Render the page for detection. Record image dimensions and the page-to-image transform. Persist a lossless image when downstream code needs it, otherwise retain enough information to render it reproducibly. Release page, image and text handles promptly.

**Evaluation:** Reopen PDFs independently and compare each expected physical page range with the output. Check index conversion, dimensions, rotation and source hashes.

**Acceptance:** Every known page has exactly one status record. Every successful page has valid geometry and a render reference or recipe. Report failed pages separately. A complete pass requires zero unresolved page failures.

## 1.3 — Detect regions with Docling Layout Heron

1. Confirm the actual model artifact, revision, input tensor names, types, image preprocessing and output coordinate convention. Use the installed adapter when compatible. Do not guess runtime signatures.
2. Load one detector session per worker outside the page loop. Start with one worker and batch size 1. Avoid simultaneous PDFium calls on different threads.
3. Run detection on pages without valid matching results. Verify source hash, page, model revision, preprocessing and threshold before reusing a result.
4. Keep raw labels, scores, page-space boxes and region IDs. Preserve captions, footnotes, titles and section headers as supporting regions. A picture prediction alone does not identify a chart.
5. Start with 0.50 as a provisional score threshold if none exists. Keep borderline candidates available for review. Compare missed and duplicate regions before changing the threshold.
6. Merge only genuine overlapping duplicates. Never merge nearby charts solely because they share a page. Retain valid nested text and table regions.

**Evaluation:** Match detections to independently reviewed regions of the same class one-to-one at IoU ≥ 0.50. IoU is the intersection area divided by the union area. Report true positives, false positives, misses, precision, recall and sample size per class. Match charts as pictures at detector level, then evaluate chart routing separately.

**Acceptance:** Locate both charts on Economic Survey p54, the scanned table on annexure p6 and the financial table on CAG p98. Record missing annotations as PENDING. Four selected regions do not establish full-corpus accuracy.

## 1.4 — Preserve coordinates and assign extraction routes

Use one documented canonical coordinate system. For new records prefer PDF points with the origin at the top left of the displayed page. Apply the actual inverse resize, padding, rotation and crop transforms to all four corners of a model box. Keep the original box and transform metadata. Do not apply a second rotation to already rotated coordinates.

| Region or evidence | Phase 2 route | What to retain |
|---|---|---|
| Readable native paragraph | native_text | Text ranges and source boxes |
| Digital table | digital_table | Table box, nearby header and caption references |
| Chart, map or unresolved picture | visual | Crop reference, caption, legend candidates and visual subtype if known |
| Scanned text or image-only content | scanned | Raster area, source page and orientation |
| Scanned table | scanned + table_rebuild | Both scan and table boxes when present |
| Scanned chart | scanned + visual | Original crop and links to labels |
| Ambiguous or empty layout | review | Reason, original page and follow-up action |

Content type and scan status are separate. A mixed page can have several routes. Keep original region IDs intact across passes. A native page containing tables must not lose the surrounding paragraphs.

**Evaluation:** Inspect overlays on the original page. Test rotated and cropped pages using known coordinates. Verify every region has a real parent page and valid route.

**Acceptance:** No invented boxes, invalid dimensions, orphaned regions or unsupported certainty. Synthetic coordinate round trips stay within one rendered pixel. Any missing location or unsupported region is recorded for review. A page with no detections must be accounted for explicitly.

## 1.5 — Publish local artifacts

Keep existing paths and contracts when compatible. The following structure is a default for missing modules.

~~~text
project/
  Data/                            original reports
  src/inspection/
    __init__.py
    pdf_inspector.py               CLI and orchestration
    inventory.py                   source identity and discovery
    pages.py                       PDFium signals and rendering
    layout.py                      existing Heron adapter or thin wrapper
    geometry.py                    coordinate transforms
    routing.py                     region classification
    evaluation.py                  independent quality checks
  tests/
    test_pdf_inspector.py
    test_layout.py
    test_geometry.py
    test_routing.py
  artifacts/inspection/<run_id>/
    manifest.json                  versions, settings, hashes and completion
    document_inventory.json        one entry per original path
    page_inventory.jsonl           one record per physical page
    regions.jsonl                  one record per detected region
    review_queue.jsonl             ambiguous pages or regions
    errors.jsonl                   operational failures
    inspection_summary.json        totals, timing and routing counts
    evaluation.json                machine-readable checks
    evaluation.md                  human-readable report
    overlays/                      selected visual checks
~~~

Example routing excerpt. It illustrates the contract only. Actual detection records must include measured coordinates, model revision and detector score when available.

~~~json
{
  "document_id": "example-doc",
  "filename": "es2024-25_money_prices_ORGANIZER-MODIFIED.pdf",
  "page_index": 53,
  "pdf_page": 54,
  "printed_page": "126",
  "region_id": "example-p54-r2",
  "detector_label": "Picture",
  "candidate_type": "chart",
  "candidate_identifier": "IV.13",
  "routes": ["visual"],
  "reason_codes": ["picture_with_chart_caption"]
}
~~~

Write UTF-8 records in stable order. Use staging paths and atomic file replacement. Publish the completion manifest last. Preserve previous successful outputs. Stream pages and regions rather than retaining the entire corpus in memory.

**Evaluation:** Reload the outputs, validate links, compare unchanged runs and exercise an interrupted write. Separate production files from test fixtures.

**Acceptance:** All files parse and share the correct run fingerprint. No duplicate keys, dangling crop paths or partially published results. Unchanged runs produce equivalent identities, routes and counts. Compare timing separately.

## 1.6 — Evaluate and hand off

| Required spot check | Pass condition |
|---|---|
| Modified Economic Survey 2024–25, money and prices, PDF p54 | Printed page 126 if available. Two distinct chart boxes and a native text route. Keep IV.12 and IV.13 separate. |
| annexure_scanned.pdf, PDF p6 | Printed page 95 if available. Preserve the scanned table and route it to OCR and reconstruction. |
| CAG Report 08, PDF p98 | Printed page 82 if available. Detect Table 6.1 and retain associated text. |
| Economic Survey 2023–24, state economy and external, PDF p61 | Record readable native text with the original page and document identity. |

Use these cases only in evaluation. Do not hardcode filenames or answer values into the classification logic. Add independently selected mixed, rotated, low-text and ordinary pages. Report the sample separately from corpus coverage.

For every gate record expected, observed, denominator, status, evidence path and corrective action. FAIL takes precedence over PENDING. Use PASS only for verified checks. A blocked model download or missing reference annotation cannot count as a successful test. OCR accuracy and numerical chart extraction belong to Phase 2.

**Performance report:** Separate session load, page analysis, rendering, layout inference and writing. Report pages processed, reused pages, fresh pages, median and P95 time, total elapsed time and peak RAM when measurable. Do not present cache-hit latency as inference speed.

**Release gate:** All mandatory checks above pass, original documents remain unchanged, and a read-only Phase 2 adapter can resolve the page and region records. If the full run is unfinished, report sample-only readiness. Do not automatically start Phase 2.

## Python standards and tested helpers

Use small typed functions, explicit input/output contracts, pathlib and descriptive names. Keep pure rules separate from PDF and model I/O. Reuse equivalent functions already in the project.

~~~python
from collections import Counter
from hashlib import sha256
from math import isfinite
from pathlib import Path


def file_digest(path: Path) -> str:
    """Hash the report without loading the whole PDF into memory."""
    digest = sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def page_errors(total: int, pages: list[int]) -> dict[str, list[int]]:
    """Detect missing pages even if duplicates keep the total unchanged."""
    if total < 1:
        raise ValueError("Expected at least one page")
    counts = Counter(pages)
    expected = set(range(1, total + 1))
    return {
        "missing": sorted(expected - counts.keys()),
        "unexpected": sorted(counts.keys() - expected),
        "duplicates": sorted(p for p, n in counts.items() if n > 1),
    }


def valid_box(box: tuple[float, float, float, float],
              width: float, height: float) -> bool:
    """Check a converted top-left box in the same units as the page."""
    x0, y0, x1, y1 = box
    return (all(isfinite(v) for v in (*box, width, height))
            and 0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height)
~~~

### Error handling and tests

| Failure | Required behavior |
|---|---|
| Missing folder or no PDFs | Exit with a clear error and no success manifest. |
| Corrupt or encrypted PDF | Record the failure and continue independent documents. |
| Page read failure | Record page ID and error class. Close handles and continue. |
| Missing model or runtime mismatch | Preserve native inventory and mark layout blocked. No silent model substitution. |
| Invalid box | Preserve the raw prediction for diagnosis and quarantine it from highlighting. |
| Unavailable RAM or disk | Stop safely, keep committed artifacts intact and report the incomplete stage. |
| Source changes during the run | Mark affected results stale. Do not publish mixed snapshots. |

Test the pure functions with pytest. Use synthetic fixtures for corrupt inputs, duplicate pages, mixed layouts, rotated boxes and interruption. Run real detector integration checks separately from mocked unit tests. Log stage, page ID, timings and error type without dumping report text or credentials.

## Antigravity prompts

Attach this guide and run the prompts in order.

### Prompt A — Audit existing work

~~~text
Audit Phase 1 of the 10-stage CIT PS03 architecture. Work read-only. Inspect the existing inspection pipeline, actual layout model, dependencies, previous inventory files, Phase 2 consumers and any active Pass A or Pass B job. Do not stop workers, edit live files or reinstall packages.

Report existing capabilities against sections 1.1–1.6. Check whether existing page layouts came from Heron or another detector. Identify compatible artifacts that can be reused, gaps and staged output locations. Distinguish observed facts from unknowns. Do not start extraction or a full-corpus rerun.
~~~

### Prompt B — Implement the missing steps

~~~text
Complete Phase 1 only using the attached guide and audit findings. Preserve working code, local storage, original PDFs and downstream schema compatibility. Use isolated outputs. If another job is active, do not interfere with it. Keep the actual installed model configuration unchanged. Report any mismatch with the planned Heron detector before switching models.

Implement discovery, hashes and edition metadata, PDFium page inspection, rendering, Heron region detection where configured, coordinate transforms, multi-route classification, safe artifact writing and evaluation. Reuse valid existing results. Do not run OCR, chart inference, table reconstruction, external APIs, chunking or database services.

Use small typed functions with descriptive names, short docstrings and meaningful exceptions. Suggested responsibilities are discover_pdfs, file_digest, inspect_page, render_page, detect_regions, map_box_to_page, choose_routes, validate_inventory and publish_run. Avoid duplicating the repository's existing helpers.

Write unit tests per stage and run them. Validate a representative sample first. Generate overlays and inspect the four required pages if available. If a check cannot be executed, mark it PENDING and explain why. Report real commands, modified files, measured times and failures. Never hardcode the expected results.
~~~

### Prompt C — Validate and release

~~~text
Use the Phase 1 guide to evaluate the sample and existing full-corpus outputs. If the sample passes and no competing job is running, process only missing or incompatible pages in an isolated run. Never overwrite live inventories. If no Heron model is available, report the model-dependent checks as pending rather than inventing results.

Independently verify unique document/page keys, source digests, physical page ranges, detector provenance, boxes, route coverage, sample overlays and JSON integrity. Test repeatability on a frozen sample. Report layout precision and recall only for annotated cases. Record fresh inference timing separately from cache reuse.

Write evaluation.json and evaluation.md with PASS, FAIL or PENDING for every gate. Include the actual README commands for sample, full run, test and evaluation. Verify downstream compatibility with a dry read only. Return the artifact locations, unresolved issues and Phase 2 readiness. Stop without starting Phase 2.
~~~
