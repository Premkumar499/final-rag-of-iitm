# Phase 5 — Embedding and indexing experiments

**Outcome** — Build separate, reloadable local indexes for keywords, dense text, metadata and visual pages. Every hit must resolve to the original evidence. Keep the candidate configurations separate until retrieval evaluation and your approval in Phase 7.

**Pipeline** — Pin Phase 4 inputs → plan experiments → check model compatibility → build metadata and BM25 → encode text → encode pages → test recovery → evaluate and hand off.

This is an implementation guide. No corpus benchmark or winning model is assumed. Start with Prompt A at the end.

## 5.1 — Freeze the Phase 4 handoff

1. Open the explicitly selected `data/phase_04/comparisons/<input_hash>/eligible.json`. Resolve only full PASS candidates. Never choose a folder by modification time.
2. For each candidate, verify COMPLETE and the hashes of manifest.json, chunks.jsonl, parents.jsonl, assets.jsonl and other declared artifacts. Pin the matching Phase 3 run, source PDF hashes and page-image manifest. Never follow a newer CURRENT during an experiment.
3. Validate unique chunk IDs, parent links, ordered references, source spans, page numbers, box precision, asset hashes and edition boundaries. Keep printed labels separate from one-based physical pages.
4. Use chunk text for text indexes. Keep parents available for context expansion. Exclude parent-only text, review items, gold answers, evaluation fixtures and generated captions from the searchable corpus. Route verified visual-only items to the page index.
5. If a full handoff is unavailable, build synthetic previews in a separate directory. Report real corpus results as PENDING.

**Acceptance** — Every candidate resolves to one immutable input snapshot. Duplicate IDs, edited source files, missing parents and unverified references fail the affected build. Verify that Phase 1–4 files remain unchanged.

## 5.2 — Plan controlled experiments

These checkpoints make the model families in the architecture concrete. Preserve any already approved exact checkpoint in the repository and record differences. Pin model, tokenizer and processor revisions before running. Model names below link to their original model cards.

| Role | Candidate | Encoding contract |
|---|---|---|
| Primary dense reference | [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3) | Use dense output only, plain passages and queries. Keep BM25 independent. |
| Small BGE control | [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) | Plain documents. Prefix retrieval queries with `Represent this sentence for searching relevant passages: ` including the trailing space. |
| Multilingual control | [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) | Use `passage: ` for documents and `query: ` for questions. |
| Lightweight English control | [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | Plain inputs. The default 256-wordpiece limit can exclude larger chunks. |
| Instruction-based control | [Qwen/Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) | Plain documents. Use the pinned query instruction below and the checkpoint's pooling configuration. |
| Visual page retrieval | [ModernVBERT/colmodernvbert](https://huggingface.co/ModernVBERT/colmodernvbert) | Encode original page images and query text with the matching processor. Preserve multiple vectors per page for late interaction. |

Proposed fixed Qwen query template, with a real newline before Query:

```text
Instruct: Given a question about government reports, retrieve passages that contain supporting evidence.
Query: {question}
```

Store the exact query and document transformations in each manifest. Apply them once. Test for accidental double prefixes. Use local assets only by default. Report absent models as SKIPPED with exact missing files or dependencies. Never substitute another checkpoint under the original name.

### Experiment order

| Run | Change | Hold fixed |
|---|---|---|
| A | Build BM25 and metadata for each eligible chunker | Tokenization rules and corpus snapshot |
| B | Compare chunkers using BGE-M3 | Encoder revision, normalization and similarity |
| C | Compare dense models on one explicitly designated compatible control chunker | Exact chunk IDs, text and coverage |
| D | Build a reusable visual page index | Page image hashes, rendering settings and processor |
| E | Expand to additional compatible pairs if resources allow | Same validation and reporting rules |

If the control is too long for MiniLM, request a shorter candidate from Phase 4 and run all comparison models on that same candidate. Never compare a partial subset against full-corpus results as if coverage were equal. Late chunking remains a separate optional experiment requiring token-level states and verified span alignment. Keep it disabled in the baseline.

**Acceptance** — Write a plan with one row per requested combination, input hash, revision, device, precision and status. No model or chunking winner is selected.

## 5.3 — Preflight before heavy computation

- Count text chunks, unique pages, eligible image assets and references. Record the reason for each exclusion. Check all text lengths using the actual tokenizer with prefixes and special tokens, truncation disabled. Respect the smallest applicable model, wrapper and configured limit.
- On overflow, save offending IDs, actual lengths and limit. Mark the pair INCOMPATIBLE. Return to Phase 4 for a new candidate. Do not silently truncate, re-split or drop rows.
- Probe one short and one long input per model. Infer output dimensions from actual tensors. Reject non-finite, zero or inconsistent vectors. Keep model evaluation mode and gradients disabled.
- Estimate dense payload bytes as chunk count × dimension × bytes per element. Estimate visual bytes from actual sampled patch counts × dimension × bytes per element. Report index metadata, cache and temporary disk separately. These are estimates until measured.
- Start on CPU for metadata and BM25. On a 6 GB GPU, load one encoder at a time and begin with batch size 1. Increase only after measuring headroom on long inputs. On memory exhaustion, halve the batch and retry the failed batch only. At size 1 stop or use an explicitly configured CPU run. Record device changes separately. No GPU fit or speed is guaranteed.

**Acceptance** — All eligible texts fit without truncation. Every branch has a validated dependency list and a resource estimate. Prove a deliberately oversized input is rejected before the full job starts.

## 5.4 — Build local metadata and BM25

### Metadata

Assign deterministic integer row IDs by sorted chunk ID within each candidate. Write rows.jsonl mapping row ID to chunk ID, parent ID, document ID, edition, modality and all evidence references. Store year and unit only if verified. Keep unknown values null.

Build local inverted maps from report, edition, physical page, period and modality to sorted row IDs. Use document and page together as a page key. Index all referenced pages with their roles so a header hit can be distinguished from a body hit. Validate filters against a direct scan.

### Keyword index

Use a small Python BM25 implementation with local JSONL postings and NumPy arrays, or reuse an existing tested local BM25 backend. Record the scoring variant. For a new backend start with k1 = 1.2 and b = 0.75 as experimental settings.

- Preserve original text separately. Build the same search tokens for documents and queries. Normalize Unicode and case for search. Preserve Tamil combining marks, report codes, decimal values, signs, fiscal years and units.
- For ₹10,08,558 crore retain the grouped number and add the validated alias 1008558. Do not treat a decimal point as a thousands separator. Keep IV.12 distinct from IV.13. Never add an alias inferred from uncertain OCR.
- Store term frequencies by row, document frequencies, row lengths, average length, corpus size and tokenizer version. Count alias tokens consistently. Reject an empty corpus and document empty-token rows.
- Use the following reference formula once per distinct query token for this baseline.

```text
idf = log(1 + (N - df + 0.5) / (df + 0.5))
score = sum(idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / avg_length)))
```

**Acceptance** — Compare against a direct Python scorer on a tiny fixture. Test repeated terms, unseen words, exact chart IDs, Indian numbers, Tamil, a year range and the same page number in two PDFs. Verify no positive lexical hit for an absent token. Metadata filters must match direct scans exactly.

## 5.5 — Encode text and build an exact dense index

1. Use the model's documented pooling and a shared adapter exposing separate document and query methods. Retain the original searchable text unchanged.
2. Cache by full rendered input, checkpoint revision, tokenizer, pooling, prompt, precision and preprocessing version. Reuse an embedding for identical text while retaining distinct row IDs and citations.
3. Encode length-bucketed batches and scatter outputs back to their original row positions. Never use batch completion order as row order.
4. Convert dense results to float32 and L2-normalize each row. Save a local NumPy .npy matrix. Load read-only with memory mapping and pickle disabled. Use blocked dot products as the exact cosine baseline. No vector database or approximate index is needed for this experiment.
5. Validate dimensions and compatible model identity at query time. Matching dimensionality alone does not imply vectors share the same embedding space.

**Acceptance** — Exactly one finite, nonzero vector per eligible text row. Norm error ≤ 0.00001 after normalization. Reloaded fixture scores match an independent cosine implementation within 0.00001. Use ascending row ID to break equal scores. Confirm shuffled batches do not change citations.

## 5.6 — Build the visual page index

Use a full verified Phase 1 page render for each page linked to eligible content. If only crops exist, report the missing render and keep crop experiments separate. Preserve page hash, rendering scale, orientation and the link from each page to Phase 4 chunks and approved regions.

1. Distinguish page identity from pixel identity. Two reports may share identical pixels. Reuse compute while keeping both page identities.
2. Use the pinned ColModernVBERT processor for images and text. Keep the native multi-vector representation with valid lengths or masks. Save variable-length page vectors in numeric shards with offsets. Never average them into dense text vectors.
3. On a small fixture, compare reloaded scores to the processor's official score method. For a custom MaxSim implementation, each valid query vector takes its maximum similarity over valid page vectors. Sum across valid query vectors. Exclude padding before the maximum.
4. A page match identifies a candidate page. It cannot establish an exact chart value or cell. Phase 6 must resolve relevant evidence and later verification must support the claim before highlighting. Never expose a review-only observation as verified.

**Acceptance** — All planned pages accounted for, no broken offsets, no padding contribution and one correct page mapping per record. Compare float32 fixture scores to the reference within 0.0001. Test two charts on one page and duplicated images across editions. If unavailable, mark visual retrieval PENDING or SKIPPED and label any release text-only.

## 5.7 — Organize files and recovery

```text
configs/indexing.json
src/indexing/
  __init__.py
  contracts.py          # Typed plan, row and manifest
  reader.py             # Frozen Phase 4 artifacts
  planning.py           # Model limits and resource estimates
  metadata.py           # Filter postings and source links
  lexical.py            # Tokenizer and BM25
  encoders/
    __init__.py
    dense.py            # Query and document adapters
    visual.py           # Page and query processor
  vectors.py            # Normalization and exact search
  storage.py            # Safe numeric shards and checksums
  evaluation.py         # Independent reference checks
  pipeline.py           # Orchestration only
  cli.py                # Plan, preview, build, validate, compare
tests/indexing/
  fixtures/
  test_contracts.py
  test_lexical.py
  test_dense.py
  test_visual.py
  test_recovery.py
  test_integration.py
data/phase_05/
  previews/
  cache/<encoder_fingerprint>/
  runs/<input_hash>/<chunker_hash>/
    rows.jsonl
    metadata/
    bm25/
    dense/<encoder_hash>/
      vectors.npy
      manifest.json
      metrics.json
      COMPLETE
  visual/<page_set_hash>/<processor_hash>/
    pages.jsonl
    offsets.npy
    shards/
    manifest.json
    metrics.json
    COMPLETE
  comparisons/<input_hash>/
    experiment_plan.json
    comparison.md
    eligible.json
```

Give metadata and BM25 their own manifests and completion markers. Fingerprint every dependency, including row order. Write validated temporary shards on the target filesystem, atomically replace them and write COMPLETE last. Use a single writer per output. On restart reuse only matching, hash-verified shards. Preserve previously published candidates. Treat missing files, quota errors, malformed inputs and memory exhaustion as distinct failures. Never log credentials or document bodies.

**Acceptance** — Interrupt midway, corrupt one shard, change one prompt and reorder the rows. Confirm invalidation occurs at the correct scope. Verify unchanged cache hits, deterministic IDs and identical row mappings. Compare recomputed floating-point outputs using declared tolerances.

### Minimal preview configuration

```json
{
  "mode": "preview",
  "phase4_eligible_path": null,
  "output_root": "data/phase_05",
  "allow_network": false,
  "device": "cpu",
  "batch_size": 1,
  "branches": ["metadata", "bm25"],
  "bm25": {"k1": 1.2, "b": 0.75},
  "dense_candidates": [],
  "visual_candidate": null,
  "truncate": false
}
```

A null path permits synthetic previews only. For full mode supply the actual eligibility path. Enable model branches explicitly with local paths and pinned revisions. The preview must never be presented as a multimodal benchmark.

### Reusable Python reference helpers

These small standard-library functions provide independent test oracles for the optimized backend. Use the list-based cosine scorer only on fixtures.

```python
from collections.abc import Sequence
from math import fsum, hypot, isfinite, log1p


def bm25_term(tf: int, df: int, total: int, length: int, average: float,
              k1: float = 1.2, b: float = 0.75) -> float:
    """Return one term's BM25 contribution for a valid corpus."""
    if not (0 <= tf <= length and 0 <= df <= total and total > 0):
        raise ValueError("invalid term or corpus counts")
    if not (isfinite(average) and average > 0 and isfinite(k1)
            and k1 > 0 and 0 <= b <= 1):
        raise ValueError("invalid scoring parameters")
    if tf == 0:
        return 0.0
    if df == 0:
        raise ValueError("observed term missing from postings")
    weight = log1p((total - df + 0.5) / (df + 0.5))
    penalty = k1 * (1 - b + b * length / average)
    return weight * tf * (k1 + 1) / (tf + penalty)


def unit_vector(values: Sequence[float]) -> tuple[float, ...]:
    """Reject unusable encoder outputs before indexing."""
    norm = hypot(*values)
    if not isfinite(norm) or norm == 0:
        raise ValueError("invalid vector norm")
    return tuple(value / norm for value in values)


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("dimension mismatch")
    return fsum(a * b for a, b in zip(unit_vector(left), unit_vector(right)))
```

### Offline smoke tests

```python
from math import isclose, log

assert isclose(bm25_term(1, 1, 3, 5, 5), log(8 / 3))
assert bm25_term(0, 0, 3, 5, 5) == 0
assert bm25_term(1, 1, 3, 3, 5) > bm25_term(1, 1, 3, 7, 5)
assert isclose(cosine([3, 4], [6, 8]), 1.0)
assert cosine([1, 0], [0, 1]) == 0
assert cosine([1, 0], [-1, 0]) == -1
for bad in ([], [0, 0], [float("nan")], [float("inf")]):
    try:
        unit_vector(bad)
    except ValueError:
        continue
    raise AssertionError("invalid vector accepted")
```

## 5.8 — Evaluate and release to Phase 6

Reuse the Phase 4 cases below only in test fixtures. Verify ground truth against the PDFs before scoring. Check each expected fact through its row, source reference and visual page link where available.

| Report | Physical page | Evidence to trace |
|---|---:|---|
| es2024-25_money_prices_ORGANIZER-MODIFIED.pdf | 54 | Two separate charts. IV.12, India, onion, 2021–22, 31.7 million tonnes. IV.13, India, tomato, 2023–24, 21.3 million tonnes. Printed page 126. |
| annexure_scanned.pdf | 6 | Table 4.6. For the 535 mm non-bituminous provision, Department executed is 360 mm (Existing). Printed page 95. |
| cag_report08_vivad_se_vishwas_p1-150.pdf | 98 | Table 6.1. Amount locked under appeal on 31 January 2020 is ₹10,08,558 crore. Printed page 82. |
| es2023-24_state_economy_external.pdf | 61 | Preserve the FY23 India–Mauritius trade total of USD 554.5 million and its surrounding sentence. |
| kerala_budget_speech_2026-27.pdf | 120 | Preserve ₹32 crore for Registration and ₹95.85 crore for Revenue as separate facts. Do not calculate their sum during extraction. |

### Proposed release gates

| Check | Acceptance target |
|---|---|
| Coverage | 100% of declared eligible inputs represented in each passing branch. Report denominators by modality. |
| Source integrity | All five regression pages trace correctly, zero orphan mappings, no fabricated highlight precision. |
| Numeric integrity | Zero NaN, infinite, zero-norm or accidentally truncated rows. |
| Search correctness | Independent fixture scores and exact metadata results meet the tolerances above after reload. |
| Recovery | All corruption, resume, cache invalidation and isolation tests pass. |
| Resource reporting | Record wall time, cold and warm throughput, cache hits, peak RAM, peak VRAM where available, disk bytes and failed batches. |
| Multimodal handoff | At least one compatible metadata, BM25, dense and visual combination passes on the same input scope. |

Separate correctness from retrieval quality. Do not impose top-1 accuracy for self-matches when duplicate vectors exist. Report ties. Keep the planned unseen questions sealed. Evaluate real question Recall@K, evidence coverage, page accuracy, fusion and reranking in Phases 6–7.

Write one comparison row per candidate with scope, checkpoint revision, status, counts, measured resource use, failures and artifact paths. Label missing measurements unavailable. Use PASS, FAIL, PENDING, SKIPPED or INCOMPATIBLE with reasons. Give each passing branch its own entry in eligible.json with validated paths, hashes, row mappings, query preprocessing and score convention. Mark supported combinations explicitly. A missing visual index permits text-only experiments but leaves full multimodal release pending. Never promote a winner automatically.

## Antigravity development prompts

Run in sequence with this guide available in the repository.

### Prompt A — Read-only project audit

> Inspect the existing project without changing code or starting model jobs. Find the Phase 4 eligible file, approved candidates, parent and evidence schemas, page renders and local checkpoints. Report exact paths, counts, hashes, model revisions, available hardware and free disk where measurable. Trace one scanned cell and one chart to their PDFs. Identify reusable code and list concrete blockers. Do not read secret values, download models, call OCR or change earlier stages.

### Prompt B — Implement offline foundations

> Implement sections 5.1–5.4 and the preview configuration using existing repository conventions. Add typed contracts, a manifest reader, a deterministic row map, metadata filters and local BM25. Keep pure scoring functions separate from file I/O and CLI orchestration. Validate path containment, hashes, source references and preview isolation. Add independent tests for numeric aliases, Tamil, repeated terms, duplicate editions and missing parents. Use temporary directories. Run existing lint, type and test checks. Report commands, changed files and measured outcomes.

### Prompt C — Add dense experiments

> Implement the model registry, token preflight, separate query and document encoders, caching, memory-aware batching and exact local dense search. Preserve already approved checkpoint choices. Use offline local paths only. Start with one compatible BGE-M3 preview, then run other explicitly configured candidates in isolation. Skip missing weights and reject overlong inputs without truncation. Test shuffled batches, identical texts with separate citations, wrong model identity, broken vectors and score parity. Never generate fake measurements for missing models.

### Prompt D — Add visual page retrieval

> Implement the visual branch in 5.6 independently of the text branches. Use the pinned ColModernVBERT processor, verified local page images and stable page identities. Preserve multi-vector outputs and masks. Compare reload scores with the processor scorer. Test duplicate pages, variable lengths, two charts on one page, rotated images and missing assets. Preserve actual region precision and distinguish page hits from verified evidence. If the checkpoint is missing, test storage using clearly labeled synthetic fixtures and report real visual validation PENDING.

### Prompt E — Recovery, evaluation and handoff

> Implement atomic checkpointing and the comparison report in 5.7–5.8. Simulate interruption, corruption, low-memory retries and changed configuration. Run preview tests first. Execute only explicitly enabled full candidates when Phase 4 is eligible and preflight checks pass. Report per-branch denominators, resource measurements, failures, skipped experiments and unresolved links. Create eligible.json for independently passing branches and declare compatible combinations. Preserve existing successful outputs. Stop before query decomposition, RRF fusion, reranking, answer generation or database migration. Do not select the winning configuration.
