# Phase 4 — Configurable chunking experiments

**Goal** — Build several reproducible ways to split the same verified government reports into searchable chunks. Keep the source of every statement, table cell and chart observation available for highlighting. Pass eligible candidates to Phase 5 without selecting a winner.

**Order** — Freeze the Phase 3 input → build evidence units → configure experiments → split and assemble → validate citations → save local artifacts → compare and hand off.

The baseline runs on CPU with local files. It needs no Chandra or Groq key, new OCR, GPU, database or model download. Token experiments require a local tokenizer. Semantic experiments may use a locally available approved encoder. Keep the existing models and earlier stages unchanged.

## 4.1 Freeze the input

Resolve `data/phase_03/CURRENT` once. Pin the corresponding run under `data/phase_03/runs/`. Confirm COMPLETE, a passing full evaluation, compatible schema and matching hashes. Read only ready.jsonl for chunk content. Never use review.jsonl, raw OCR dumps, practice answers or evaluation fixtures as searchable content.

Inspect real field names. Phase 3 places the original record under source and derived text and observations beside it. Adapt at the reader boundary. Record input hash, schema, code version, configuration, tokenizer revision and any model revision. Use one snapshot across all candidates. If Phase 3 is pending, work on isolated synthetic fixtures and mark corpus results PENDING.

**Test and accept** — Change CURRENT midway, remove COMPLETE, alter a hash, inject a duplicate ID and insert an unverified record. The pinned run must stay fixed. Invalid input blocks a full build. No input file may be modified.

## 4.2 Build reusable evidence units

A unit is a source-backed piece of content before splitting. Give each unit an ID, document ID, edition, physical page, printed label, reading order, content type and one or more evidence references. Order by verified reading order, never by filename alone. Use a deterministic fallback with an explicit warning when reading order is uncertain.

| Source | Minimum unit | Context to keep |
|---|---|---|
| Paragraph or scan | Sentence or paragraph | Section, relevant note and original OCR or native region |
| Table | One row or a cell with its header chain | Table ID, row, column, period, unit, notes and cell references |
| Chart | One series observation for a category or period | Chart ID, title, axes, legend, value label, unit and crop |
| Map | One supported location and legend association | Map ID, location, category or range, legend and crop |
| Image without extracted text | Verified visual reference | Original page, region and image path, no generated caption |

Preserve the original numeric display and any validated normalized values separately. Do not add totals, infer missing values, convert currencies or merge editions. For an observation that depends on a header on another page, attach both source references. Keep the cell on its own physical page.

**Test and accept** — Trace one unit per available modality to the PDF. Account for every ready evidence ID, including visual-only items. No invented caption, lost qualifier, detached header or orphaned child is acceptable. Missing modalities remain untested.

## 4.3 Define the experiment matrix

Use the same input and evaluation fixtures for every candidate. The following values are proposed starting points for experiments. They are not measured optima. Enable candidates by explicit configuration. Never use a fallback tokenizer while reporting results as if the requested tokenizer ran.

| Candidate | How to split | First experiment |
|---|---|---|
| Fixed character | Windows over prose in Unicode code points | 1,200 characters, overlap 0 or 120 |
| Fixed token | Windows using a pinned local tokenizer with offsets | 256 or 512 tokens, overlap 0 |
| Sentence | Pack whole sentences up to the budget | 256 tokens |
| Paragraph | Pack complete paragraphs | 512 tokens |
| Recursive | Section → paragraph → sentence → safe token boundary | 512 tokens |
| Sliding window | Repeat part of the preceding window | 256/32 and 512/64 tokens |
| Semantic | Split on adjacent sentence similarity drops | Freeze encoder and threshold using development pages only |
| Layout-aware | Follow sections, columns and region order | 512 tokens |
| Parent–child | Small searchable children point to larger context | 192-token children, 768-token parents |
| Context header | Add sourced heading and period to the searchable text | Compare with the same packer without prefix |
| Page and document | Retain whole contexts as parents | Index bounded children only |
| Table-aware | Pack complete rows with repeated header references | Compare one row with bounded row groups |
| Chart-aware | Group observations within one chart | Compare one observation with one series |
| Adaptive multimodal | Route by verified region type | Recursive prose, table rows, chart observations and map units |
| Proposition or late chunking | Separate optional research paths | Defer generated claims. Late chunking requires token-level encoder states in Phase 5. |

For fair comparisons, keep structured units intact in prose experiments. Vary one setting at a time. First compare prose splitters with the same structured policy. Then fix the prose control and vary table and chart grouping. Use the same underlying units for mixed strategies. Label every deferred or unavailable variant with a reason. Do not silently drop a modality to improve a score.

### Example local configuration

Save as `configs/chunking.json`. This small first run compares the effect of overlap. It does not set a production default.

```json
{
  "mode": "preview",
  "phase3_root": "data/phase_03",
  "output_root": "data/phase_04",
  "allow_network": false,
  "tokenizer_path": null,
  "experiments": [
    {"id": "chars_1200_0", "strategy": "character", "size": 1200, "overlap": 0},
    {"id": "chars_1200_120", "strategy": "character", "size": 1200, "overlap": 120}
  ],
  "structured": {"table": "row", "chart": "observation", "map": "location"},
  "cross_page_body": false
}
```

**Test and accept** — Reject unknown strategies, duplicate experiment IDs, invalid sizes and overlap outside 0 ≤ overlap < size. Missing optional dependencies produce a named SKIPPED result. Require an explicit full-build mode. Check that changing one parameter creates a new experiment fingerprint.

## 4.4 Assemble chunks and keep citations

1. Never cross document or edition boundaries. Keep primary bodies page-local in the first run. Represent multi-page parents as ordered references. Never invent a single box spanning pages.
2. Preserve original text in the evidence store. Track half-open Unicode offsets [start, end) into Phase 3 clean_text. For token splitting use tokenizer offsets to slice that string. Do not reconstruct source text by decoding token IDs.
3. Mark title, header, legend, footnote and body references separately. Distinguish retrieved text from added context. Count prefixes and separators against the actual tokenizer budget. Keep visual-only items in an asset manifest for Phase 5.
4. Protect numeric values, signs, units and qualifiers. Move unsafe prose cuts to a safe boundary or flag the candidate as failed. Split wide rows into sourced cell groups with the same row key and applicable headers. Keep an indivisible oversized unit in an exceptions file. Never truncate or silently omit it.
5. Preserve top-left PDF-point boxes, physical page, printed label, crop path and original precision. A paragraph reference warrants a paragraph highlight even if only one sentence was retrieved. Never advertise cell accuracy for a region box.
6. Derive stable chunk IDs from the experiment fingerprint, ordered references, source spans, parent identity and rendered text. Preserve repeated text when its sources differ. Create parent IDs before child IDs to avoid circular hashing.

### Synthetic record showing two highlight targets

The table header supplies the unit. The cell supplies the value. The UI can open both regions. Coordinates and identifiers here are illustrative.

```json
{
  "chunk_id": "demo-row-1",
  "experiment_id": "table_row_demo",
  "document_id": "demo",
  "edition": "v1",
  "type": "table_row",
  "parent_id": "demo-table-1",
  "text": "Length (mm) | 360",
  "bbox_space": "pdf_points_top_left",
  "refs": [
    {"evidence_id":"h1","role":"header","pdf_page":6,"printed_page":"95","bbox":[40,90,150,112],"precision":"cell","source_span":[0,11],"chunk_span":[0,11]},
    {"evidence_id":"c1","role":"body","pdf_page":6,"printed_page":"95","bbox":[40,112,150,135],"precision":"cell","source_span":[0,3],"chunk_span":[14,17]}
  ]
}
```

**Test and accept** — For each copied span, compare the chunk substring with its evidence substring. Verify all parent links, page numbers, boxes and assets. Every source-derived span must resolve. Only documented formatting separators may be unsourced. Require zero broken links, mixed editions or falsely precise highlights.

## 4.5 Organize the implementation

Adapt names to the existing package. Reuse Phase 3 manifest, geometry and atomic-write utilities when compatible.

```text
configs/chunking.json
src/chunking/
  __init__.py
  contracts.py          # Typed units, references, chunks and results
  reader.py             # Pinned Phase 3 input and schema adapter
  units.py              # Evidence to ordered units
  strategies/
    __init__.py
    windows.py          # Character and token offsets
    prose.py            # Sentence, paragraph and recursive packing
    structured.py       # Tables, charts and maps
    hierarchy.py        # Layout, parents and children
    semantic.py         # Optional offline encoder
  provenance.py         # Span mapping and source validation
  registry.py           # Explicit strategy names and requirements
  storage.py            # Run fingerprints, page shards and resume
  evaluation.py         # Metrics and failure examples
  pipeline.py           # Orchestration
  cli.py                # Preview, build, evaluate and compare
tests/chunking/
  fixtures/
  test_windows.py
  test_structured.py
  test_provenance.py
  test_recovery.py
  test_pipeline.py
data/phase_04/
  previews/
  runs/<input_hash>/<experiment_hash>/
    shards/
    chunks.jsonl
    parents.jsonl
    assets.jsonl
    exceptions.jsonl
    manifest.json
    metrics.json
    COMPLETE
  comparisons/<input_hash>/
    comparison.md
    eligible.json
```

### Reusable Python helpers

Use this generator for candidate character windows over one prose unit. The caller must still apply the protected-boundary and source checks in 4.4. Never use it on flattened tables. The identity helper expects JSON-compatible data without runtime timestamps.

```python
from collections.abc import Iterator
from hashlib import sha256
import json


def character_windows(text: str, size: int, overlap: int) -> Iterator[tuple[int, int]]:
    """Yield half-open character spans without a redundant trailing window."""
    if type(size) is not int or type(overlap) is not int:
        raise TypeError("size and overlap must be integers")
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError("require size > 0 and 0 <= overlap < size")

    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        yield start, end
        if end == len(text):
            break
        start = end - overlap


def stable_id(payload: dict[str, object]) -> str:
    """Hash the ordered evidence references and experiment settings."""
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, allow_nan=False,
        separators=(",", ":")
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
```

### Offline smoke tests

Run with the helpers above. Move these checks into the repository test runner during implementation.

```python
assert list(character_windows("", 4, 1)) == []
assert list(character_windows("abcd", 4, 1)) == [(0, 4)]
assert list(character_windows("abcdefg", 4, 1)) == [(0, 4), (3, 7)]
for size, overlap in [(0, 0), (4, -1), (4, 4), (2, 3)]:
    try:
        list(character_windows("abc", size, overlap))
    except ValueError:
        continue
    raise AssertionError("invalid settings accepted")

sample = "₹10,08,558 crore\nதமிழ்"
for width in range(1, len(sample) + 1):
    for shared in range(width):
        spans = list(character_windows(sample, width, shared))
        covered = {i for start, end in spans for i in range(start, end)}
        assert covered == set(range(len(sample)))
        assert all(0 <= start < end <= len(sample) for start, end in spans)

assert stable_id({"a": 1, "b": 2}) == stable_id({"b": 2, "a": 1})
assert stable_id({"page": 1}) != stable_id({"page": 2})
```

**Test and accept** — Run the helper checks plus repository tests for null text, Unicode combining marks, exact limits, giant cells, revised editions, multi-page tables, damaged assets and missing parents. Require explicit failures for invalid contracts and no regression in earlier phases.

## 4.6 Save and resume safely

Process one document at a time. Write temporary shards on the target filesystem, validate them, then atomically replace. Keep a single manifest writer. Record input hashes, configuration, code revision, dependencies, counts and exceptions. On resume, reuse only matching, verified shards. Rebuild affected parent links when a source changes. Merge deterministically by document, physical page, reading order and ID. Keep timings outside content hashes.

Use typed functions and small modules. Log stage, experiment, document, page, evidence ID and error code. Do not log raw reports or secret values. Fail a corrupt experiment without deleting successful siblings. Never accept preview artifacts as full results. Write COMPLETE only after all required candidate gates pass.

**Test and accept** — Interrupt a write, corrupt a shard and rerun unchanged input. A resumed build must match a clean build by output hashes. No duplicate records, stale parents or incomplete published runs.

## 4.7 Compare candidates and release to Phase 5

Use the Phase 3 regression pages only for evaluation. Verify the expectations against the actual PDFs. Keep all gold data out of production logic.

| Report | Physical page | Check after chunking |
|---|---:|---|
| es2024-25_money_prices_ORGANIZER-MODIFIED.pdf | 54 | Two separate charts. IV.12, India, onion, 2021–22, 31.7 million tonnes. IV.13, India, tomato, 2023–24, 21.3 million tonnes. Printed page 126. |
| annexure_scanned.pdf | 6 | Table 4.6. For the 535 mm non-bituminous provision, Department executed is 360 mm (Existing). Printed page 95. |
| cag_report08_vivad_se_vishwas_p1-150.pdf | 98 | Table 6.1. Amount locked under appeal on 31 January 2020 is ₹10,08,558 crore. Printed page 82. |
| es2023-24_state_economy_external.pdf | 61 | Preserve the FY23 India–Mauritius trade total of USD 554.5 million and its surrounding sentence. |
| kerala_budget_speech_2026-27.pdf | 120 | Preserve ₹32 crore for Registration and ₹95.85 crore for Revenue as separate facts. Do not calculate their sum during extraction. |

For page 54, ensure each chart observation resolves to its own chart. For the scan, verify the correct row, column and qualifier survive together. For multi-report questions, test each fact separately and preserve both citations. Do not concatenate reports to make a question easier. Add a map and revision fixture where available. Keep the planned 30 unseen questions sealed for final evaluation. Use the planned 50 development questions only if they have been created and reviewed.

| Proposed gate | How to evaluate | Required for eligibility |
|---|---|---|
| Input accounting | Distinct ready IDs represented by chunks or linked assets divided by ready IDs | 100%, no review IDs |
| Body coverage | Union of covered body offsets per prose unit divided by required body offsets | 100% excluding explicitly recorded whitespace |
| Structured coverage | Observations with complete applicable headers, notes, units and references divided by expected observations | 100% on verified structured units |
| Citation integrity | Resolve each reference and compare source spans, page, precision and box | Zero broken references |
| Critical fact preservation | For each gold fact find one chunk with its required context, including explicit expandable parents | All five page checks pass. Report direct and expanded results separately |
| Budget compliance | Count oversize items after adding headers and separators | Zero unresolved overflows for the declared budget |
| Reproducibility | Compare clean, repeated and resumed content hashes | Identical outputs |
| Resource reporting | Count chunks, median and P95 length, elapsed time, peak RAM and output bytes | Report by strategy and modality |

Also measure repeated body characters as total copied body length divided by distinct covered source characters. Count by evidence ID and offset. Report prefix cost separately. A value of 1 means no repeated body content. Do not compare token lengths from different tokenizers as equivalent. Mark zero denominators unavailable.

Produce a comparison table with candidate, configuration, scope, coverage, direct fact preservation, expanded fact preservation, repetition, P95 length with units, runtime, storage, failures and status. Use PASS, FAIL, PENDING or SKIPPED with reasons. Only full PASS candidates enter eligible.json. If none pass, stop and report the failing evidence IDs. Never choose a winner automatically.

**Phase 5 handoff** — Send each eligible candidate's manifest, chunks, parent links and asset references to embedding and indexing experiments. Recheck actual model token limits with prefixes before indexing. Keep indexes separate by candidate. Measure retrieval recall, page accuracy and answer quality later in Phases 6–7. Chunk coverage alone cannot establish retrieval quality.

## Antigravity prompts

Use these prompts in order with this Markdown file available in the repository.

### A — Audit without edits

> Inspect the repository and Phase 3 handoff. Resolve CURRENT once, locate the manifest, evaluation, assets and ready records, and report actual paths and schema differences. Trace one prose, scanned table and chart example to its source. Check existing tokenizer assets and test tools without network calls. Identify reusable utilities and report whether full execution is possible. Do not change files or launch earlier stages.

### B — Implement contracts and baseline

> Implement sections 4.1–4.5 using existing project conventions. Keep Phase 1–3 code and outputs intact. Create the reader, typed evidence units, validation, provenance mapping, registry, JSON configuration and CLI. Implement the two character controls first, with safe numeric boundaries and identical structured routing. Preserve visual references and distinguish parent context from body spans. Add synthetic tests for every boundary condition. Run them and show commands, results and changed files. No external API, model download or database.

### C — Add experimental strategies

> Implement the applicable candidates from 4.3 as independent functions behind the same interface. Add token, sentence, paragraph, recursive, sliding, layout, parent–child, header, page, document, table, chart and adaptive strategies. Use local tokenizer offsets and count the complete serialized text. Add semantic splitting only with an available approved local encoder. Record unsupported configurations as SKIPPED with a reason. Defer late chunking to Phase 5. Test wide tables, continued headers, adjacent charts, revised values and identical text from different sources. Keep all evaluation answers outside pipeline code.

### D — Recovery and evaluation

> Implement deterministic shard storage, resume, comparison and the gates in 4.6–4.7. Run interruption, invalid-input and corruption tests in temporary directories. Build an isolated preview first. If the Phase 3 full gate passed, run the explicitly configured offline candidates against the frozen input. Validate source overlays and record any uninspected checks as PENDING. Report exact counts, denominators, failures, timings, memory and file paths. Run the existing test, lint and type checks. Distinguish pre-existing issues from regressions. Produce eligible.json without ranking a winner. Stop before embedding or indexing.
