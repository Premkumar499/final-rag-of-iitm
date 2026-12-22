# Phase 6 — Retrieval and reranking experiments

**Goal** — Given a question, return a ranked list of traceable evidence for each fact the question needs. Measure whether keyword search, dense vectors, visual search, fusion, decomposition and reranking improve coverage. Keep all qualifying configurations available for Phase 7.

**Boundary** — This phase produces evidence and diagnostics. It does not generate final answers, declare conflicts, perform calculations or decide final refusals. Preserve the existing Chandra extraction outputs, local files and model choices. No OCR jobs, database, agent framework or new hosted service.

**Order** — Validate Phase 5 → prepare development queries → run single retrievers → fuse rankings → test query strategies → rerank → assemble evidence → evaluate and hand off.

Start with Prompt A at the end. All numeric settings below are proposed experiment controls. No performance result has been measured on your reports.

## 6.1 — Pin a compatible index set

Read the explicitly selected `data/phase_05/comparisons/<input_hash>/eligible.json`. Use only PASS branches and combinations declared compatible. Resolve manifests and COMPLETE markers. Verify content hashes, row order, chunker revision, document scope, encoder and tokenizer revisions, normalization, query templates and visual processor. Snapshot these dependencies in the run manifest.

- Resolve BM25 and dense row IDs to the same chunk identity before combining results. Never combine integer row IDs from different indexes.
- Keep Phase 4 parent links and Phase 3 verified evidence references available. Do not add parents to the ranking as independent votes.
- Resolve a visual page by document ID, edition, physical PDF page and source hash. Keep printed page labels for display only.
- Refuse to load corrupt or incompatible artifacts. If the visual branch is missing, permit explicitly labeled text-only experiments. Never report them as multimodal.
- If Phase 5 is unavailable, use isolated synthetic fixtures. Do not rebuild earlier phases.

**Acceptance** — Tests must reject reordered rows, mismatched query encoders, changed hashes, missing parents and a visual index from another snapshot. Confirm no upstream writes.

## 6.2 — Prepare the development questions

Use the planned 50 development questions if reviewed and available. Keep the planned 30 unseen questions sealed for Phase 7. If only practice questions exist, report their actual count and label the run a pilot. Never manufacture benchmark results or mix paraphrases across development and unseen splits.

Keep runtime inputs separate from evaluator labels. The retrieval process receives only the question ID and text. A separate evaluator joins gold labels after rankings are written. Include text, scanned tables, charts, maps, multi-report comparisons, revised values, calculations and unsupported questions.

Synthetic evaluation example:

```json
{
  "id": "demo-01",
  "question": "How did the revised length compare with the original length?",
  "type": "revision",
  "required_groups": [
    {"fact": "original", "alternatives": [["old-cell", "old-header"], ["old-sentence"]]},
    {"fact": "revised", "alternatives": [["new-cell", "new-header"]]}
  ]
}
```

Each inner list requires all its evidence IDs. Any one alternative satisfies its group. Both groups are needed for the example. Use stable evidence IDs across chunkers. Separately annotate acceptable document-page pairs for page scoring. Unsupported questions have no required groups and a reviewed unsupported label. Never pass these annotations to the query planner.

**Acceptance** — Every positive group has at least one verified gold path. Where a gold source was lost upstream, report an upstream coverage failure and keep it in end-to-end denominators. Reject leaked labels, duplicate IDs and split overlap.

## 6.3 — Establish independent retrieval baselines

Use identical questions, source scope, filters and output cutoffs across paired trials. Begin with 20 candidates per branch. Report at K = 1, 3, 5 and 10. A short result list stays short.

| Branch | Implementation | Important test |
|---|---|---|
| BM25 | Reuse the Phase 5 tokenizer, numeric aliases, postings and scoring variant. Skip zero-score hits. | Distinguish IV.12 from IV.13 and grouped Indian currency from unrelated digits. |
| Dense | Apply the manifest query transform exactly once. Normalize the query and compute blocked exact dot products against the matching matrix. | Compare with an exhaustive fixture scorer and reject wrong model identities. |
| Visual | Encode the question with the same ColModernVBERT processor. Score valid page vectors using the matching late-interaction scorer. | Exclude padding, keep identical images from separate editions distinct. |
| Metadata | Apply explicit document, edition, year and modality constraints as filters. | Compare with direct scans. An explicit report constraint must never be silently removed. |

Use a separate unfiltered control. Keep ambiguous years and inferred modalities as soft preferences in experimental variants. Never require both report names to match a single record in a comparison. Run one scoped search per report or use their union. Log empty filter outcomes.

**Acceptance** — Exact fixture rankings and ties match independent scorers. Every hit resolves to the correct source. Dense and visual rankings can return irrelevant nearest neighbors, so a non-empty list alone never establishes support.

## 6.4 — Fuse rankings without mixing pages and chunks

Use reciprocal rank fusion (RRF) on ranks starting at 1. For each candidate, sum 1 / (c + rank) over the lists where it occurs. Start with c = 60. Give each branch one vote per distinct identity. Do not add raw BM25, cosine and visual scores.

1. **Text control** — Fuse BM25 and dense chunk rankings on stable chunk IDs.
2. **Multimodal experiment** — Project each text list to unique primary body pages, preserving first occurrence and assigning consecutive page ranks. Fuse those lists with visual page results using the common page key. Keep secondary header links as context.
3. **Resolve pages** — For each selected page, retrieve eligible Phase 4 children from metadata. Rank them within the page by text score or the configured reranker. Use a fixed per-page cap of three for the first run. Compare round-robin expansion with text-only ranking at equal final evidence budgets.
4. **Protect precision** — A page without a supported child remains a page-only lead. It can earn page credit but cannot earn cell evidence credit. Never copy a page score to every cell as independent support.

Keep raw scores, ranks, each RRF contribution and the expansion order. Record truncated candidate counts. A page with many chunks must not receive extra votes from one branch.

**Acceptance** — Hand-check a small ranking with duplicates, ties, missing branches and two reports with page 6. Reject mixed page and chunk keys. Test that irrelevant cells on the correct page receive no evidence credit.

## 6.5 — Run bounded query strategy experiments

Define the plan before each search. Repeat the same retrieval and fusion pipeline for each variant. Keep the original question available as a control.

| Variant | Proposed rule |
|---|---|
| Direct | Search the unchanged question. |
| Decomposition | Split into at most four independently searchable facts. Keep entities, years, report names, revision labels and units. |
| Multi-query | Add at most two alternate phrasings that preserve meaning. Do not add predicted answers. |
| Multi-hop | Allow one follow-up search based on a supported entity from the first hop. Stop after two hops total or when no new source appears. |
| Fixed routing | Use a versioned rule table for chart, table, precise identifier and comparison queries. Keep a full hybrid control. |

Example question — “How much did the revised expenditure differ from the original estimate for the same year?” Retrieve the original estimate and revised estimate independently. Keep both editions and units. Leave subtraction to Phase 9.

Use deterministic rules or manually reviewed plans for offline fixtures. Label manually prepared plans separately from automatic planning. The existing Groq planner can be evaluated only when explicitly enabled with the configured model and credentials. Read secrets from the environment. Send only the required query text, validate the returned structure and record latency and usage without logging secrets. If disabled or unavailable, mark the Groq trial SKIPPED. Never treat a direct-query fallback as a successful decomposition.

Cap total retrieval calls per question across all facts and branches. Start with 12 branch calls per variant, counting retries. Run variants separately. If a planned fact would be skipped, record budget exhaustion and incomplete coverage. Merge paraphrases within each fact before allocating slots across facts. Preserve the best candidate per fact when K permits, then fill remaining slots round-robin. Record facts that could not fit. Do not let repeated paraphrases outweigh a missing second report.

**Acceptance** — Every subquery maps to its parent question. Reject changed numbers, invented dates, missing comparison operands, unlimited retries and cyclic hops. Record cost and latency per original question.

## 6.6 — Compare reranking methods

Freeze the input shortlist for each paired reranking experiment. Cache it before reranking. Start with up to 20 candidates and return at most 10. Keep the question, candidate texts, page references and budget identical.

| Variant | Method |
|---|---|
| No reranking | Preserve the upstream order. This is the baseline. |
| Qwen3-Reranker-0.6B | Score query and text pairs using the pinned local checkpoint. Retain the original rank for stable ties. |
| Visual MaxSim | Rescore unique pages attached to the text shortlist using the visual processor. Keep existing child order within each page. |

For [Qwen3-Reranker-0.6B](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B), follow the pinned model card's instruction, query and document formatting, chat prefix and suffix, left padding and final yes/no token logits. Compute the two-logit softmax score for yes. This is a relevance score, not a probability that the answer is correct. Validate against the checkpoint's reference example. Use a fixed retrieval instruction across trials.

- Count the full formatted pair before scoring. Log overflow and mark the trial incompatible if required pairs cannot fit. Never silently truncate evidence or drop an inconvenient candidate.
- Score each fact against its own candidates. Preserve separate fact rankings. Do not use a single overall score to remove one side of a comparison.
- For visual reranking compare page orders at page level. An image-only page has no Qwen text score. Report coverage and use a separately labeled compatible comparison subset if necessary.
- Load one heavy model at a time on the 6 GB GPU. Cache query embeddings and shortlists locally. Start with batch size 1, measure peak memory and increase cautiously. If a run cannot fit, report the failure or run a separate CPU trial. Do not promise GPU fit.

**Acceptance** — Every reranked candidate comes from the frozen shortlist. No duplicate or missing IDs before the final cutoff. Test score parity, swapped batch order, empty lists, long pairs and repeated pages. Report helpful and harmful rank changes separately.

## 6.7 — Save traceable evidence

Keep the full trace on disk. The following synthetic result shows a partial comparison. The second value is missing, so downstream code must not calculate a difference.

```json
{
  "question_id": "demo-01",
  "experiment_id": "demo-hybrid",
  "coverage_state": "partial",
  "missing_fact_ids": ["revised"],
  "hits": [{
    "rank": 1,
    "fact_ids": ["original"],
    "chunk_id": "old-row",
    "evidence_ids": ["old-cell", "old-header"],
    "refs": [
      {"evidence_id":"old-cell","document_id":"report-a","edition":"original","pdf_page":6,"printed_page":"95","bbox":[40,112,150,135],"precision":"cell"},
      {"evidence_id":"old-header","document_id":"report-a","edition":"original","pdf_page":6,"printed_page":"95","bbox":[40,90,150,112],"precision":"cell"}
    ],
    "bbox_space": "pdf_points_top_left",
    "branch_ranks": {"bm25": 1, "dense": 2},
    "rrf_score": 0.03252247488101534
  }]
}
```

Track runtime states such as candidates_found, partial, empty and error using the planner's requested facts. Gold completeness belongs only in evaluation. Preserve different editions, qualifiers and unequal values. Deduplicate identical chunk IDs while retaining all fact IDs and source references. Do not merge different pages by text similarity.

**Acceptance** — Reopen every saved reference against the pinned snapshot. Numeric statements must keep header or legend support. Review-only evidence, fabricated boxes and unsupported exact highlights are forbidden. A system error must remain distinguishable from an empty result.

## Project structure

```text
configs/retrieval.json
src/retrieval/
  __init__.py
  contracts.py       # Typed query plans, hits, references and traces
  reader.py          # Phase 5 manifest validation
  planning.py        # Direct and bounded query variants
  filters.py         # Verified metadata constraints
  lexical.py         # Phase 5 BM25 adapter
  dense.py           # Matching query encoder and exact search
  visual.py          # Page ranking and MaxSim
  fusion.py          # RRF and stable ordering
  expansion.py       # Page-to-child mapping and fact allocation
  reranking.py       # Baseline and local Qwen adapter
  storage.py         # Cache, atomic commits and restart
  pipeline.py        # Orchestration only
  cli.py             # Preview, run and replay
src/evaluation/
  retrieval_metrics.py
  compare_retrieval.py
tests/retrieval/
  fixtures/
  test_contracts.py
  test_fusion.py
  test_planning.py
  test_reranking.py
  test_metrics.py
  test_recovery.py
data/phase_06/
  previews/
  cache/
  runs/<snapshot>/<experiment>/
    manifest.json
    plans.jsonl
    shortlists.jsonl
    results.jsonl
    failures.jsonl
    metrics.json
    COMPLETE
  comparisons/<snapshot>/
    comparison.md
    eligible.json
```

Adapt to the current project structure. Keep evaluation code outside runtime retrieval. Use type hints, small pure functions, dependency injection for models, explicit error types and structured logs. Log IDs and timings without raw document content or keys. Store necessary question traces locally with restricted access.

### Safe first-run configuration

```json
{
  "mode": "preview",
  "eligible_path": null,
  "allow_network": false,
  "query_strategy": "direct",
  "branches": ["bm25", "dense"],
  "candidate_depth": 20,
  "rrf_constant": 60,
  "reranker": "none",
  "output_k": 10,
  "metric_cutoffs": [1, 3, 5, 10],
  "max_branch_calls": 12,
  "max_hops": 2,
  "max_facts": 4
}
```

Null input selects synthetic fixtures only. For a full run require an explicit eligible path, compatible branch IDs and reviewed development inputs. The preview must never be labeled as corpus evaluation.

### Reusable Python reference functions

These dependency-free examples operate on one ID namespace at a time. The caller validates that IDs belong to the correct snapshot and type.

```python
from collections.abc import Sequence
from math import fsum

Group = Sequence[Sequence[str]]


def fuse_rankings(lists: Sequence[Sequence[str]], c: int = 60) -> list[tuple[str, float]]:
    """Use one vote per candidate per branch and deterministic ties."""
    if type(c) is not int or c < 0:
        raise ValueError("invalid RRF constant")
    votes: dict[str, list[float]] = {}
    for ranking in lists:
        for rank, item in enumerate(dict.fromkeys(ranking), start=1):
            if not item:
                raise ValueError("empty candidate ID")
            votes.setdefault(item, []).append(1.0 / (c + rank))
    scores = [(item, fsum(parts)) for item, parts in votes.items()]
    return sorted(scores, key=lambda pair: (-pair[1], pair[0]))


def group_coverage(hits: Sequence[Sequence[str]], groups: Sequence[Group],
                   k: int) -> tuple[int, int] | None:
    """Count facts supported by the union of references in the first k hits."""
    if k < 1:
        raise ValueError("k must be positive")
    if not groups:
        return None
    found = {ref for hit in hits[:k] for ref in hit}
    covered = 0
    for group in groups:
        if not group or any(not option for option in group):
            raise ValueError("missing gold alternative")
        covered += any(set(option) <= found for option in group)
    return covered, len(groups)
```

### Offline smoke tests

```python
from math import isclose

assert fuse_rankings([]) == []
assert fuse_rankings([["a", "a", "b"]]) == fuse_rankings([["a", "b"]])
ranked = fuse_rankings([["a", "b"], ["b", "a"]])
assert [item for item, _ in ranked] == ["a", "b"]
assert isclose(ranked[0][1], 1 / 61 + 1 / 62)
groups = [[["cell", "header"], ["sentence"]], [["revised"]]]
hits = [["cell"], ["header"], ["revised"]]
assert group_coverage(hits, groups, 1) == (0, 2)
assert group_coverage(hits, groups, 2) == (1, 2)
assert group_coverage(hits, groups, 3) == (2, 2)
assert group_coverage([["sentence"]], groups, 1) == (1, 2)
assert group_coverage([], [], 5) is None
```

## 6.8 — Evaluate and hand off to Phase 7

### Controlled comparison order

1. Compare BM25, dense and visual independently. Compare all three at page level.
2. Compare text RRF with single text branches. Then compare page RRF with and without visual search.
3. Freeze one declared control and vary metadata filters, decomposition, multi-query, multi-hop and fixed routing individually.
4. Freeze candidate pools and compare no reranking, Qwen text reranking and visual MaxSim at compatible granularities.
5. Test combined variants only after isolated comparisons. Record every change and total search budget. Retain failed and negative results.

### Metrics and denominators

| Metric | Calculation |
|---|---|
| Hit@K | Fraction of answerable questions with at least one relevant result in the first K. |
| Precision@K | Relevant unique results divided by K. Count absent slots as misses. |
| Recall@K | Retrieved relevant unique IDs divided by all relevant IDs of the same type. Report page and evidence recall separately. |
| MRR@K | Mean reciprocal rank of the first relevant hit, zero on a miss. |
| nDCG@K | Discount graded relevance by log2(rank + 1) and divide by ideal DCG. Use fixed reviewed grades or binary labels. |
| Fact coverage@K | Mean fraction of required groups satisfied by the first K results. |
| All-evidence@K | Fraction of answerable questions for which every required group is satisfied. Report multi-report and revision cases separately. |
| Unsupported questions | Report empty-result count and candidate score distributions separately. Do not count nearest neighbors as verified answers. |
| Efficiency | Cold and warm P50/P95 latency, branch calls, model time, peak RAM/VRAM, cache hits and optional API usage. |

Use unique IDs at the declared granularity. For evidence within K chunks, score the union of their actual support IDs and label it evidence recall at K chunks. Keep page-only matches separate. Exclude zero-denominator rows from the corresponding mean and report counts. For incomplete relevance judgments label metrics provisional. Record failures as misses for answerable cases and report technical failure counts separately.

### Regression pages inherited from Phase 5

Use these cases only for validation. Check them against the PDFs before scoring. Never inject the expected values into retrieval queries.

| Report | Physical page | Expected support |
|---|---:|---|
| es2024-25_money_prices_ORGANIZER-MODIFIED.pdf | 54 | Two separate charts. IV.12, India, onion, 2021–22, 31.7 million tonnes. IV.13, India, tomato, 2023–24, 21.3 million tonnes. Printed page 126. |
| annexure_scanned.pdf | 6 | Table 4.6. For the 535 mm non-bituminous provision, Department executed is 360 mm (Existing). Printed page 95. |
| cag_report08_vivad_se_vishwas_p1-150.pdf | 98 | Table 6.1. Amount locked under appeal on 31 January 2020 is ₹10,08,558 crore. Printed page 82. |
| es2023-24_state_economy_external.pdf | 61 | Preserve the FY23 India–Mauritius trade total of USD 554.5 million and its surrounding sentence. |
| kerala_budget_speech_2026-27.pdf | 120 | Preserve ₹32 crore for Registration and ₹95.85 crore for Revenue as separate facts. Do not calculate their sum during extraction. |

### Release criteria

- **Correctness** — All deterministic fixture checks pass. Every returned reference resolves. Zero cross-snapshot joins, fabricated boxes or leaked evaluation labels.
- **Coverage** — Account for every development question with a result or explicit error. A full trial requires zero unresolved technical errors. Report each regression case as hit, miss or pending. A genuine retrieval miss is a measured result and must remain visible in comparisons.
- **Recovery** — Fingerprint the query, plan, index versions, filters, budgets, prompt, precision and reranker. Write one atomic result per question, merge in stable order, then write COMPLETE. Interrupt and resume. Require unchanged cached ranking IDs and no duplicate records. Invalidate only affected results when a setting changes.
- **Reporting** — Save question-level differences, source failures, denominators, latency and resource use for every attempted experiment. Separate offline, hosted and manually planned trials. Mark unmeasured values unavailable.
- **Handoff** — Use PASS, FAIL, PENDING, SKIPPED or INCOMPATIBLE for experiment integrity. Require at least one reproducible baseline and a compatible visual trial before claiming a full multimodal handoff. Do not invent accuracy thresholds or discard weak results. Send all valid candidates and their failure analysis to Phase 7 for comparison and user approval.

## Antigravity development prompts

### A — Audit first

> Inspect the repository and Phase 5 outputs without editing files. Locate the eligible manifest, compatible combinations, source mappings, available query encoders, visual processor and local Qwen reranker. Report actual development question counts without opening the unseen split. Trace one chart and one scanned table row to the original page. Identify missing dependencies and whether a full run is possible. Do not download models, call Groq, rerun OCR or rebuild indexes.

### B — Implement independent retrievers

> Follow sections 6.1–6.3. Reuse working Phase 5 search and metadata functions. Create small typed adapters with explicit input checks and shared hit contracts. Keep gold data inaccessible to the retrieval process. Implement direct-query preview and independent BM25, dense and visual controls. Test incompatible indexes, identical page numbers across documents, Indian amounts, Tamil, exact chart identifiers and empty filters. Report all changed paths and executed checks.

### C — Implement fusion and query strategies

> Implement sections 6.4–6.5. Separate page keys from chunk keys. Add deterministic RRF, page expansion, per-fact allocation and traceable query plans. Implement direct, decomposition, multi-query, bounded multi-hop and fixed routing as independent settings. Use mocked planners for tests. Keep Groq disabled by default and reuse the existing client only when explicitly enabled. Test missing operands, repeated paraphrases, conflicting editions, budget exhaustion and cyclic queries. Preserve the original direct baseline.

### D — Add reranking and evidence output

> Implement sections 6.6–6.7. Persist the exact shortlist before reranking. Add no-rerank, local Qwen and visual MaxSim variants with explicit compatibility checks. Follow the pinned model reference format and validate scores. Preserve all source links, units, dates, headers and qualifiers. Test batch reordering, overflow, empty candidates, two charts on one page, a missing second report and duplicate editions. Use synthetic tests if model files are unavailable. Label model checks pending until run.

### E — Evaluate and report

> Implement section 6.8 with independent metrics, atomic recovery and per-question traces. Run the offline fixture suite, lint and type checks, then explicitly configured development experiments when prerequisites pass. Compare single branches, RRF, query variants and rerankers with fixed budgets. Include regressions and missing evidence. Report actual metrics, denominators, commands, changed files and artifact paths. Keep the unseen questions sealed. Stop before choosing a winner, generating answers, adding agents or changing storage.
