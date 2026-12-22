# Phase 3 — Cleaning, normalization and local evidence storage

**Goal** — Give Phase 4 a reliable set of records to chunk. Every searchable fact must lead back to its original PDF, physical page and available highlight region.

**Pipeline** — Inspect Phase 2 → validate source links → clean a copy → normalize facts → check visual context → partition evidence → publish local files → evaluate.

Run on CPU. Read existing PDFium, pdfplumber and Chandra results offline. No new OCR calls, PaddleOCR, GPU, LLM, database, embeddings or chunking in this phase. Preserve Phase 1 and 2 files. This is a development specification. All acceptance targets below require measurement.

## 3.1 Inspect the handoff

Read the Phase 2 manifest and completion markers. Locate actual schema versions, field names, crop root and page dimensions before coding. Keep source hashes, edition, extractor, run ID and parent links. If edition is unknown, keep it null. Use the physical one-based PDF page for navigation and keep the printed label separately.

- Account for complete, needs_review, failed and skipped_blank pages. Require a reason for each blank skip.
- A partial run may generate a clearly labeled preview in a separate directory. Never promote it to the approved store.
- Stop publication on unreadable input, unknown schema, inconsistent hashes, duplicate IDs or missing page states. Report file and line number. Leave the previous successful run available.

**Evaluate** — Compare page keys with the Phase 1 inventory and evidence IDs with Phase 2. Test a truncated JSONL line and a missing marker. **Accept** when every expected page is accounted for once and both faults block publication.

## 3.2 Clean without losing evidence

Keep the entire source record under `source`. Derive `clean_text` separately. Apply Unicode NFC, normalize line endings and collapse horizontal whitespace only within prose lines. Preserve paragraph breaks, names, minus signs, superscripts and footnote markers. Keep structured cells separate. Flag repeated running headers as metadata only after checking page position and repetition. Retain table headers and captions. Skip automatic spelling correction and dehyphenation.

**Evaluate** — Run twice on the same text. Include Tamil, rupees, line breaks, negative numbers and nulls. **Accept** when cleaning is idempotent, source fields remain identical and no fixture loses a numeric token or qualifier.

## 3.3 Normalize facts conservatively

Use structured Phase 2 fields first. For prose, retain the whole sentence. Create a numeric observation only when its entity, metric and applicable time and unit are supported. Preserve multiple observations separately with their source spans or cell IDs. Never select the first number by default.

| Raw evidence | Derived fields | Safeguard |
|---|---|---|
| ₹10,08,558 crore | amount "1008558", currency INR, scale crore | Keep original grouping in source. |
| USD 554.5 million | amount "554.5", currency USD, scale million | Never convert currencies here. |
| 12.5% | amount "12.5", unit percent | Percentage points are a different unit. |
| 2021–22 | period label "2021–22" | Assign fiscal meaning only with evidence. |
| 360 mm (Existing) | amount "360", unit mm, qualifier Existing | Keep associated row and column. |
| —, N/A, unreadable | amount null, reason recorded | Never substitute zero. |
| 0 | amount "0" | Zero is a valid observation. |

Store decimal values as strings. Record whether units came from a cell, header, axis or caption and link the supporting region. Treat conflicting units, unclear brackets, OCR substitutions and uncertain year expansions as review cases. Keep original and revised figures in separate records with edition and revision labels. Cross-report comparison belongs to Phase 9.

**Evaluate** — Compare amount, sign, currency, scale, unit, period and qualifier individually against reviewed fixtures. **Accept** when all critical fixtures match exactly, ambiguous tokens produce no invented value and no edition is overwritten.

## 3.4 Preserve the visual context

| Type | Required context for a verified numeric observation |
|---|---|
| Native or scanned text | Sentence, section when available, source region |
| Table | Table ID, row and column header chain, unit and relevant notes |
| Chart | Chart ID, category or period, series, value label and axis unit |
| Map | Named location and matching legend category or range |

Retain Phase 2 chart-to-table rows with their chart parent. Never infer exact numbers from bar height or map colour. Keep separate charts on the same page separate. For a table spanning pages, link continuation records only when the table identity and headers agree. Each cell retains its own page.

Validate each box as four finite coordinates in top-left PDF points with 0 ≤ x0 < x1 ≤ width and 0 ≤ y0 < y1 ≤ height. Use page dimensions in the same orientation as the source. Preserve the stated precision. A parent region can support a region highlight only. Missing geometry remains null. Never draw a fabricated cell box. Resolve crop paths under the approved asset root and reject escaping paths.

**Evaluate** — Render overlays on the five sample pages below, including a scan and both charts. Test swapped axes, a rotated page, a missing image and out-of-bounds coordinates. **Accept** when every critical highlight covers the right region, invalid geometry is flagged and no page-only observation claims an exact highlight.

## 3.5 Partition evidence

1. Preserve the Phase 2 verification status unchanged inside source. Only verified records from complete pages with valid context, source links and region or finer geometry can enter the ready set.
2. Send extracted, needs_review, unsupported and incomplete records to review with specific reason codes. Preserve all failed page states in the manifest even if they have no records.
3. Keep one envelope per evidence ID. Store multiple facts in its observations array. Identical text on different pages or editions is legitimate. Flag possible duplicates without dropping them.
4. Check all parent references against the full input. A missing required parent blocks the affected observation. A review item must never become verified solely because its text parsed successfully.

**Evaluate** — Compare input IDs against the disjoint union of ready and review IDs. **Accept** when coverage is 100%, overlap is zero and no unresolved item enters ready.

### Example derived fields

This synthetic fragment illustrates the fields beside the complete source object. The offsets or region IDs must come from actual extraction.

```json
{
  "evidence_id": "demo-p6-r2-c4",
  "clean_text": "360 mm (Existing)",
  "observations": [
    {
      "amount": "360",
      "unit": "mm",
      "qualifier": "Existing",
      "support_id": "demo-p6-r2-c4"
    }
  ],
  "partition": "review",
  "reasons": ["missing_column_header"]
}
```

## 3.6 Publish reproducible local files

Adapt this layout to the repository. Reuse its existing helpers and test runner.

```text
src/evidence/
  __init__.py
  contracts.py       # Typed input and output validation
  source_reader.py   # Manifest and committed page reader
  cleaning.py        # Pure text functions
  numbers.py         # Decimal parsing and unit handling
  context.py         # Parent, header and legend links
  geometry.py        # Box and crop checks
  routing.py         # Ready and review decisions
  storage.py         # Atomic writes, hashes and resume
  evaluation.py      # Fixture comparisons and metrics
  pipeline.py        # Orchestration only
  cli.py             # Preview, build and evaluate commands
tests/evidence/
  fixtures/
  test_cleaning.py
  test_numbers.py
  test_context.py
  test_geometry.py
  test_routing.py
  test_resume.py
  test_pipeline.py
data/phase_03/
  previews/
  runs/<fingerprint>/
    pages/<document_id>/<pdf_page>.jsonl
    ready.jsonl
    review.jsonl
    manifest.json
    evaluation.json
    overlays/
    COMPLETE
  CURRENT
```

Stream page inputs. Fingerprint source files, asset hashes, schema, configuration and code version. Save page shards using temporary files and atomic replacement on the same filesystem. Reuse only validated matching shards. Use one writer to merge in document, numeric page, region and evidence ID order. Use deterministic UTF-8 JSON with sorted keys, strict finite numbers and a final newline. Keep variable runtime measurements outside deterministic data hashes.

Write COMPLETE last after validation. Update CURRENT atomically only after the full release gate passes. Retain previous runs. Keep images in the existing local asset tree and record relative paths and hashes. Package those assets with the store if it moves.

**Evaluate** — Interrupt a build, restart it, corrupt a shard, then change one input. **Accept** when recovery matches a clean build byte-for-byte for ready and review, stale shards are rejected and a failed build leaves CURRENT untouched.

## Reusable Python examples

Use the numeric helper on isolated number tokens only. Extract currency, scale, footnotes and units separately. Catch ValueError at the record boundary and add a review reason.

```python
import re
import unicodedata
from decimal import Decimal

NUMBER = re.compile(
    r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|"
    r"[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?"
)


def clean_prose(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = unicodedata.normalize("NFC", raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(re.sub(r"[ \t\u00a0]+", " ", line).strip()
                     for line in text.split("\n"))


def parse_amount(token: str | None) -> str | None:
    if token is None:
        return None
    value = token.strip().replace("−", "-")
    if value.casefold() in {"", "-", "—", "–", "n/a"}:
        return None
    if NUMBER.fullmatch(value) is None:
        raise ValueError("ambiguous_numeric_token")
    return format(Decimal(value.replace(",", "")), "f")
```

Example tests for the implementation after splitting the helpers into their modules.

```python
import pytest
from src.evidence.cleaning import clean_prose
from src.evidence.numbers import parse_amount


@pytest.mark.parametrize("raw, expected", [
    ("10,08,558", "1008558"), ("1,234,567", "1234567"),
    ("−95.80", "-95.80"), ("0", "0"), ("—", None), (None, None),
])
def test_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw", ["1,2,345", "3O0", "2021–22", "(45)", "10%"])
def test_uncertain_token(raw):
    with pytest.raises(ValueError):
        parse_amount(raw)


def test_cleaning_preserves_lines():
    raw = "  தமிழ்  ₹32\r\n\r\n  −1.5% "
    assert clean_prose(raw) == "தமிழ் ₹32\n\n−1.5%"
    assert clean_prose(clean_prose(raw)) == clean_prose(raw)
```

## 3.7 Evaluate and hand off to Phase 4

Reuse these Phase 2 expectations as regression fixtures only. Verify each against the PDF before treating it as ground truth. Keep answers out of production code and prompts used for data processing.

| Source | PDF page | Expected evidence |
|---|---:|---|
| es2024-25_money_prices_ORGANIZER-MODIFIED.pdf | 54 | Two separate charts. IV.12, India, onion, 2021–22, 31.7 million tonnes. IV.13, India, tomato, 2023–24, 21.3 million tonnes. Printed page 126. |
| annexure_scanned.pdf | 6 | Table 4.6. For the 535 mm non-bituminous provision, Department executed is 360 mm (Existing). Printed page 95. |
| cag_report08_vivad_se_vishwas_p1-150.pdf | 98 | Table 6.1. Amount locked under appeal on 31 January 2020 is ₹10,08,558 crore. Printed page 82. |
| es2023-24_state_economy_external.pdf | 61 | Preserve the FY23 India–Mauritius trade total of USD 554.5 million and its surrounding sentence. |
| kerala_budget_speech_2026-27.pdf | 120 | Preserve ₹32 crore for Registration and ₹95.85 crore for Revenue as separate facts. Do not calculate their sum during extraction. |

Add independently reviewed examples for maps, revised values, missing values and multi-page tables where present. Mark absent categories unavailable and use synthetic tests for their logic. Report actual counts separately.

| Proposed release check | Target |
|---|---|
| Phase 2 full handoff | PASS, no failed pages |
| Input accounting | 100% of pages and evidence IDs accounted for |
| Ready records | 100% traceable, no broken required links or invalid boxes |
| Critical sample | All five pages pass all applicable fact and overlay checks |
| Negative cases | Zero unsupported values accepted across reviewed fixtures |
| Restart and repeat | Identical ready and review hashes on unchanged inputs |
| Performance | Record wall time, peak RAM, pages per second, output size and reused pages |

Report ready count divided by total input records for each modality. Report exact matches divided by all expected observations, including missing ones. Report cell-level highlights separately from region-level highlights. An empty denominator is unavailable. Review unexpected drops in coverage before approval. A small sample cannot establish corpus accuracy.

Use PASS, FAIL or PENDING with a reason and artifact path per check. Missing real inputs or unchecked overlays mean PENDING. Only a full PASS permits publication. Phase 4 reads ready.jsonl through CURRENT and retains source IDs for every chunk. Keep review.jsonl outside all retrieval indexes.

## Antigravity development prompts

Run these in sequence. Each prompt assumes this guide is available in the workspace.

### Prompt A — Read-only audit

> Read Phase 03 and inspect the current project without editing files. Find the Phase 2 manifest, status report, schema, sample records, source PDF paths, crop root, page dimensions, tests and checkpoint helpers. List actual paths and trace one native text record, one scanned table cell and one chart observation from source to output. Identify missing fields and separate missing data from implementation errors. Report whether a full build or only a preview is possible. Do not launch OCR, call external APIs, read secret values or modify running workers.

### Prompt B — Build the transformations

> Implement sections 3.1 through 3.5 using the audited repository conventions. Preserve existing working extraction code and dependencies. Add a thin adapter for actual Phase 2 records. Create small typed functions with explicit inputs and outputs. Use pure functions for normalization and separate filesystem operations. Use descriptive names and short docstrings for ambiguous rules. Preserve every source field. Test numeric grouping, negative signs, percentages, time periods, Tamil, footnotes, zero versus missing, revision labels, parent links, two charts on one page and table continuations. Add negative tests for unverified observations and invalid coordinates. Report changed files and actual test results. Do not hardcode report-specific answers.

### Prompt C — Build storage and recovery

> Implement section 3.6 with the existing CLI pattern. Provide preview, build and evaluate commands with configurable input and output roots. Default to preview. Stream inputs and validate paths. Use a single writer, deterministic ordering and versioned manifests. Preserve the last published run on failure. Add structured logs for stage, document, page, evidence ID, reason and elapsed time. Never log raw document content or credentials. Catch specific exceptions, distinguish record reviews from fatal contract failures and return a nonzero exit code for a failed build. Test interrupted writes, duplicate IDs, stale hashes, corrupt JSONL and missing crops in temporary directories. Run existing lint, type and test checks. Show the exact commands used and distinguish pre-existing failures.

### Prompt D — Evaluate and release

> Run a local preview on available Phase 2 fixtures. Compare with the five reviewed cases in section 3.7 and produce overlay images, counts by modality, field-level mismatches and reason codes. Never claim a visual check passed unless inspected. If Phase 2 is incomplete, leave CURRENT unchanged and report pending items. When full inputs are available, run the complete local build, repeat it, compare hashes and evaluate all gates. Publish only if every required gate passes. Return the manifest and evaluation paths, measured metrics, unresolved examples and a short Phase 4 handoff. Do not start chunking or spend API credits.
