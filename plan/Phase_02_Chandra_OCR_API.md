# Phase 2 of 10 — Fast-first extraction with Chandra OCR API

**CIT PS03 · Apple M2 CPU · Local evidence files · Antigravity guide**

Start with Prompt A at the end. The change is limited to the expensive extraction paths. Keep the original reports, Phase 1 layout records, native extraction, working checkpoints and downstream interfaces intact.

**Order:** Read Phase 1 regions → try native extraction → validate → send only unresolved scans or visuals to Datalab Convert → validate the returned evidence → save page checkpoints → evaluate → hand off to Phase 3 cleaning and normalization.

No local GPU, local VLM or database is required. Chandra processing uses a hosted service. Submitted files leave the machine. The managed endpoint may use several models and does not guarantee an exclusive open-weight Chandra checkpoint.

## 2.1 — Inspect inputs and preserve existing work

- Check whether a worker is active. Do not stop it or modify live artifacts. Use a separate staging directory.
- Read the Phase 1 manifest, document_inventory.json, page_inventory.jsonl, regions.jsonl, review queue and the existing extraction reader/writer. Adapt to actual names. Verify hashes, region IDs, page dimensions, rotation and source paths.
- Reuse valid PDFium and layout data. Do not rerun Heron over 1,020 pages. If an existing layout uses another detector, record the true provenance. Missing regions or suspect geometry go to review.
- Check previously committed results before making requests. A previously reported checkpoint count is not proof of current compatibility. Keep old provider results labelled with their original provider. Never rewrite their identity as Chandra.
- Keep previous PaddleOCR, PP-StructureV3, PP-Chart2Table and Qwen code and caches intact. Leave heavy model loading disabled on the new API path. Do not uninstall anything.
- Only process PDFs and derived crops. Exclude practice questions, answer keys and this guide.

**Evaluate and accept:** Reconcile original inventory counts of 10 PDFs and 1,020 pages against the actual snapshot. Every region must resolve to its original physical page. Document any discrepancy. Incomplete input supports sample testing only.

## 2.2 — Route each region before spending credits

| Input | Local path | Datalab path |
|---|---|---|
| Digital paragraph | PDFium text and source boxes | Only when the text layer is unusable |
| Digital table | pdfplumber with cell and header checks | Unresolved table crop with header, units and notes |
| Scanned page | Reuse a valid result or prepare one page | Convert the page once, reuse its text and table blocks |
| Chart | Keep existing PDFium and pdfplumber vector geometry and labels when validated | Send an unresolved chart crop with legend, axes and caption using chart_understanding |
| Map or infographic | Preserve image and legend | Inspect supported extraction, leave ambiguous regions unresolved |
| Confirmed blank | Record the reason | Never submit |

For a mixed page, preserve every successful local region. Prefer one page request for overlapping scan regions. Only submit an additional crop when existing results lack necessary detail. Treat an ambiguous region as needs_review rather than guessing.

**Evaluate and accept:** A dry run lists each source, page, region, route, cache status, requested extras and estimated submission count. Dry run makes zero network calls. No duplicate request for the same payload and settings. Valid native text and simple tables must not call the hosted service.

## 2.3 — Integrate the hosted API

Use the [Datalab Convert reference](https://docs.datalab.to/docs/recipes/conversion/conversion-api-overview) and [Chandra repository](https://github.com/datalab-to/chandra). Check current [pricing](https://www.datalab.to/pricing) and account limits before a bulk run.

~~~dotenv
DATALAB_API_KEY=
DATALAB_API_URL=https://www.datalab.to/api/v1/convert
DATALAB_MODE=accurate
DATALAB_MAX_IN_FLIGHT=1
DATALAB_MAX_NEW_JOBS=5
~~~

These are proposed app settings. Keep secrets in the backend environment. Commit only an empty example. The five-job limit is a sample guard, not a guarantee of five billed pages. Check current credits and add-on charges. A prior screenshot showed $5, which may have changed.

1. For an uncached live request, require a configured key and an explicit live-run option. Submit multipart POST with file, mode=accurate and output_format=json. Do not send the key to a third-party proxy.
2. Prefer a temporary single-page PDF or lossless image crop to minimize uploads. For an original PDF, page_range is zero-based. Physical page 54 maps to 53. For an already isolated single-page PDF omit page_range. A range limits processing but still uploads the original file.
3. For charts request extras=chart_understanding. Do not assume recognition is complete. For optional cell highlights use output_format=html and extras=table_cell_bboxes. For optional word coordinates use HTML and word_bboxes=true. Structural boxes may incur word prediction charges. Do not enable paid extras globally.
4. Persist the returned request identifier and request_check_url immediately. Poll that URL using GET and X-API-Key only after validating HTTPS and the allowed provider host. Reject unexpected redirects. Never log credentials, signed links or raw page contents.
5. Treat failed status or success=false as failure, even when status is complete. Accept completion only after validating the actual result payload. If result_url is supplied, fetch that signed URL without X-API-Key using a separate client. Keep relevant job and billing metadata.
6. Store the raw response privately and adapt its actual schema into local evidence records. Save a redacted fixture for tests. Do not assume field names, page numbering or box units that have not been verified.
7. Start with one in-flight request. Set explicit connection, read and overall job deadlines. Back off on transient polling failures with jitter. Respect Retry-After on HTTP 429. Stop submissions on authentication or credit errors. Never blindly retry a POST when its acceptance is uncertain. Reconcile pending jobs before submitting again.

**Evaluate and accept:** Mock inline success, signed downloads, complete with success=false, 401/403, 429, timeout, invalid JSON and process interruption. No duplicate submissions after a known accepted job. No credentials sent to signed download hosts. Mark live integration PENDING until a real sample is confirmed.

## 2.4 — Map results back to evidence

Store the original filename, document ID, 1-based physical page, printed label if available, region ID, raw text, source asset, extraction method and actual verification state. Preserve crop offset, image size, padding, rotation and scale.

Convert returned boxes to the Phase 1 coordinate convention. Inspect the real response for units. Invert resizing, padding, rotation and cropping before mapping to PDF points. Transform all four corners. If only the original region is reliable, use region-level precision. Never invent cell or word locations.

For native or scanned text, preserve reading order, Indian currency grouping, signs, decimals, units and qualifiers. Keep original strings. Defer full normalization, deduplication across evidence and storage design to Phase 3.

1. Try the configured native table parser when words and coordinates are usable.
2. For scans, combine the Datalab table structure output with recognized text and locations.
3. Preserve multi-level headers, merged cells, row labels, column labels, unit, reporting period, title and notes. Keep raw strings alongside parsed values.
4. Retain both table and cell boxes where available. If only the table is located, label the precision as table-level.
5. Link continued tables only when the title, columns and units support the match. Keep each cell tied to its actual physical page.

**Evaluate:** Score reviewed cells on the complete tuple of row, column, value, qualifier and unit. A correct number from the wrong column fails.

**Accept:** Both sample table checks below pass. No guessed headers, fabricated cell coordinates or unsupported joins. Save ambiguous cells as unresolved with their original crop.


## 2.5 — Validate visual observations

Keep the original crop. Compare the returned observations against visible labels, units, series, year and legend. Check the India line independently from regional bars.

- Keep separate records for series, period, entity, value and unit. Preserve the distinction between an all-India line and regional bars.
- Store the value type as exact_label, estimate, range or unresolved. A bar height or colour range cannot establish an exact value.
- For maps, preserve named areas, legend colours and intervals. Record unreadable regions for review.
- On disagreement, inspect a higher-resolution crop once if within the job budget. Retain both candidate readings if still unresolved. An extraction disagreement is distinct from a disagreement between published reports.

**Evaluate:** Compare the complete chart ID, series, period, numeric string and unit to the source. Track missing labels, decimal errors and series swaps separately.

**Accept:** Both sample chart questions have the correct source associations. Unsupported readings remain unresolved and cannot enter the verified fact set. Never promote a model confidence score to proof of correctness.


## 2.6 — Save evidence and recover safely

Each record must carry a stable evidence ID, document ID, original filename, physical page, region ID, content type, source location, raw content, extraction method and verification status. Link child observations to their parent region. Preserve source hashes and run provenance through the manifest.

Example schema fragment showing an unresolved observation. Null coordinates are intentional here. Do not hardcode sample records.

~~~json
{
  "evidence_id": "example-p0006-r02-cell04",
  "document_id": "example",
  "filename": "example.pdf",
  "pdf_page": 6,
  "printed_page": null,
  "region_id": "r02",
  "type": "table_cell",
  "raw_text": null,
  "row_header": null,
  "column_header": null,
  "value": null,
  "unit": null,
  "qualifier": null,
  "bbox": null,
  "bbox_space": "pdf_points_top_left",
  "location_precision": "page",
  "crop_path": "pages/example/0006/r02.png",
  "method": "ocr",
  "verification_status": "needs_review",
  "reason": "unreadable_cell"
}
~~~

Use page states complete, needs_review, failed and skipped_blank. Only skip a confirmed blank page with a recorded reason. Evidence states should distinguish extracted, verified and needs_review.

Write page outputs to temporary files, validate them, then commit a completion marker last. Resume only when source, configuration, model and schema fingerprints match and committed files still validate. Rebuild the aggregate JSONL files from committed records in deterministic order. Use one writer for shared outputs. Never append duplicates on retry.

**Evaluate:** Simulate interruption, incomplete writes, changed input, corrupt checkpoints, a missing model and a second identical run.

**Accept:** No duplicate evidence IDs, missing crop references, orphaned records or unreported exceptions. A compatible restart skips successful pages and retries only eligible incomplete work. A changed source invalidates the affected entries.

## 2.7 — Independent evaluation and Phase 3 release gate

Keep the following answer checks in evaluation fixtures only. Never use them in detection, extraction, prompts or retrieval. Reuse existing sample results when compatible. If a previous five-page sample used different pages, check these missing cases separately.

| Source file | Physical page | Required observation |
|---|---:|---|
| es2024-25_money_prices_ORGANIZER-MODIFIED.pdf | 54 | Two separate charts. IV.12, India, onion, 2021–22, 31.7 million tonnes. IV.13, India, tomato, 2023–24, 21.3 million tonnes. Printed page 126. |
| annexure_scanned.pdf | 6 | Table 4.6. For the 535 mm non-bituminous provision, Department executed is 360 mm (Existing). Printed page 95. |
| cag_report08_vivad_se_vishwas_p1-150.pdf | 98 | Table 6.1. Amount locked under appeal on 31 January 2020 is ₹10,08,558 crore. Printed page 82. |
| es2023-24_state_economy_external.pdf | 61 | Preserve the FY23 India–Mauritius trade total of USD 554.5 million and its surrounding sentence. |
| kerala_budget_speech_2026-27.pdf | 120 | Preserve ₹32 crore for Registration and ₹95.85 crore for Revenue as separate facts. Do not calculate their sum during extraction. |

For a fresh run, pass the sample before scaling. For an existing full run, inspect completed outputs without disrupting the worker. Revisit failures after it finishes. Add independent reviewed pages before claiming general accuracy.

| Final check | Acceptance criterion |
|---|---|
| Source accounting | Every inventoried page has exactly one terminal status. State totals sum to the input count. |
| Extraction quality | All five sample page checks pass. Report per-type results and denominators separately. |
| Highlight readiness | Verify overlays for both charts and both tables. Every verified sample has at least a correct region box. Report finer cell or label coverage separately. |
| Unresolved evidence | No unresolved critical sample or failed page for a full pass. List all remaining noncritical review items separately. |
| Reproducibility | Resume tests pass and unchanged inputs yield stable IDs and equivalent normalized outputs. |
| Performance | Record wall time, median and P95 page latency by route, peak local RAM, API job count, cache hits and reported cost when available. Missing measurements remain unavailable. |

Write PASS, FAIL or PENDING for every check. Report sample success separately from corpus coverage. A process exit code or passing unit tests alone cannot establish extraction accuracy. If any required check is unverified, mark the handoff pending. Pass validated evidence, original paths, region links, coordinates and review flags to Phase 3 without altering source files.


The five sample pages are validation cases, not five mandatory uploads. Test the scanned annexure and chart page first. Check the remaining sample pages locally wherever possible. Report any missing paid-feature coverage. The full run requires a separate explicit job budget. Never infer total cost from page count alone.

## Folder structure and coding standard

~~~text
src/extraction/
  pipeline.py           orchestration and existing CLI
  routing.py            local checks and API eligibility
  native.py             reuse existing PDFium and pdfplumber functions
  datalab_client.py     submit, poll and retrieve results
  datalab_adapter.py    convert confirmed provider schema to local records
  geometry.py           source coordinate mapping
  validation.py         numerical and evidence checks
  storage.py            cache, job ledger and atomic checkpoints
  evaluate.py           independent sample and full-run evaluation
tests/
  test_routing.py
  test_datalab_client.py
  test_datalab_adapter.py
  test_geometry.py
  test_resume.py
artifacts/extraction/<run_id>/
  manifest.json
  request_plan.jsonl
  jobs/
  raw_responses/
  pages/
  evidence.jsonl
  page_status.jsonl
  review_queue.jsonl
  errors.jsonl
  overlays/
  evaluation.json
  evaluation.md
~~~

Reuse equivalent modules instead of duplicating them. Keep network I/O separate from parsing. Use small typed functions, pathlib, short docstrings and explicit exceptions. Stream inputs, use a single writer for shared records and protect private job files. Track submitted, pending, complete, failed and unknown job states separately from evidence verification.

A cache key identifies the bytes and processing settings. Retain a separate source mapping even when two pages share identical image bytes.

~~~python
from hashlib import sha256
import json


def request_key(payload: bytes, settings: dict[str, str]) -> str:
    """Use non-secret settings including provider, mode, format and extras."""
    config = json.dumps(settings, sort_keys=True, separators=(",", ":"))
    return sha256(config.encode() + b"\\x00" + payload).hexdigest()


def provider_page(pdf_page: int) -> str:
    """Convert an original physical PDF page into a Datalab page range."""
    if pdf_page < 1:
        raise ValueError("Physical pages start at 1")
    return str(pdf_page - 1)
~~~

Include API version, preprocessing revision, original page range when used, and any output-affecting options. Cache raw results separately from parsed records so an adapter change does not require another paid upload.

A reusable example for validating canonical source boxes after coordinate conversion:

~~~python
from math import isfinite

Box = tuple[float, float, float, float]


def validate_page_box(box: Box, width: float, height: float) -> Box:
    """Validate a top-left PDF box without silently changing its location."""
    x0, y0, x1, y1 = box
    if not all(isfinite(v) for v in (*box, width, height)):
        raise ValueError("Coordinates and page dimensions must be finite")
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError("Bounding box is empty or outside the page")
    return box
~~~

Catch geometry errors at the region boundary. Preserve the original transform and invalid coordinates for debugging in a separate error record. Do not silently clip a bad box or discard the entire document.


## Antigravity prompts

Attach this guide. Use A, B and C in order. No prompt authorizes an unrestricted paid batch.

### Prompt A — Audit existing extraction without changing it

~~~text
Read this Phase 2 guide and inspect the current repository on Apple Silicon. Identify the actual Phase 1 reader, PDFium and pdfplumber paths, layout records, current OCR and chart dispatch, validation rules, cache signatures and checkpoint format. Check for active workers without stopping them. Preserve existing optimizations and output contracts.

Map each stage to existing functions. Identify compatible completed pages, unresolved regions, failed jobs and stale results. Report unknowns honestly. Propose the smallest change that routes only unresolved extraction to Datalab Convert. Show the dry-run request plan and explain which old models will remain installed but inactive. Do not expose credentials, install packages, send data or launch another extraction run.
~~~

### Prompt B — Implement and test the adapter

~~~text
Implement only missing Phase 2 changes in an isolated working directory. Reuse the existing native extraction, validation, checkpointing, file naming and CLI. Do not modify the original documents or other phases. No local GPU, new model downloads, database or external services beyond the chosen Datalab integration.

Add small typed functions for routing, preparing a page or crop, generating the cache key, submitting, polling, retrieving results, parsing evidence, mapping source coordinates and committing page output. Keep HTTP clients injectable. Follow the documented endpoint, mode, formats, extras, polling and credential rules in this guide. Protect the key and signed result URLs. Use the actual API documentation and confirmed fixtures, never fabricated response contracts.

Implement dry-run as the default. Require an explicit live option and request limit. Block duplicate submissions on uncertain POST outcomes. Implement bounded backoff, job resumption and raw result reuse. Keep valid local regions intact if a remote job fails. Preserve unsupported values as unresolved. Do not replace any working local extraction function unnecessarily.

Write pytest tests for routing, cache invalidation, page numbering, rotated crop transforms, table header mappings, chart decimal errors, failures, signed downloads, retries and interrupted writes. Run existing regression tests and new mocked tests. Produce the five-page sample plan without uploading documents. Return files changed, real test results, projected jobs and exact CLI commands. Stop before live submissions.
~~~

### Prompt C — Controlled sample and evaluation

~~~text
Use the existing dry-run plan. Run live requests only where I have authorized hosted processing and the current job or cost limit. If authorization, key or budget is absent, complete local checks and report live integration as PENDING. Never print secrets. Do not assume previous dashboard credits are still available.

Run the five-page acceptance set, processing native evidence locally and sending only unresolved approved inputs to Datalab. Save the original source mapping, actual job IDs privately, redacted test fixtures and page checkpoints. Verify both charts, both tables, text values and visual overlays independently. Compare against existing results on identical pages. Report warm cache and fresh API runs separately.

Run the same sample again from cache and verify zero new submissions for unchanged successful inputs. Report every stage as PASS, FAIL or PENDING with measured counts, latency, costs where available, source coverage and unresolved regions. If sample gates pass, give a full-run dry-run estimate and resume command. Only process the remaining corpus if that larger run is separately authorized and budgeted. Do not proceed to Phase 3.
~~~

