# Phase 7 — Evaluation, benchmarking and configuration selection

**Decision** — Which retrieval configuration should Phase 8 use for these government reports? Compare one fixed pipeline against a question-type router. Present the trade-offs and wait for Prem's explicit approval before publishing a configuration.

**Order** — Audit Phase 6 → prepare reviewed questions → register the comparison → evaluate development runs → compare routing → freeze one proposal → test once on unseen questions → request approval → publish.

**Cost control** — Start with local Phase 6 traces. Do not submit Chandra jobs, call Groq, download weights, run OCR or rebuild indexes. Replaying saved results needs only CPU. Fresh local inference may need the previously configured device. There is no database migration.

If only five extracted pages are available, build and test the evaluator on a clearly labeled pilot. If only ten practice questions are available, report the actual count. Neither case establishes full-corpus performance. An unprocessed page is a coverage gap, never proof that the answer is absent.

## 7.1 — Audit the handoff

Read the explicitly selected `data/phase_06/comparisons/<snapshot>/eligible.json`. Verify each run's COMPLETE marker, manifest, plans, shortlists, results, failures and metrics. Cross-check Phase 5 branch IDs, Phase 4 chunker hash, Phase 3 evidence snapshot and source document editions. Do not silently follow a newer CURRENT pointer.

Build a candidate registry with one row per experiment. Retain the full chain of chunking settings, encoder revision, BM25 parameters, filters, visual retrieval, RRF constant, query strategy, retrieval depth, reranker revision, final K, device and planner cost. Resolve every hit to its source reference.

Separate comparable cohorts by corpus snapshot, question set and evaluation rules. Different chunkers legitimately have different chunk IDs. Compare them using original evidence IDs. Keep pilot, local, hosted, manually planned and incomplete runs labeled separately. An unavailable branch is SKIPPED, never a zero-latency success.

**Acceptance** — All comparable candidates use the same question IDs and source scope. Reject stale hashes, duplicate question outputs, missing references, broken parents and cross-edition identity collisions. Missing predictions count as failures in diagnostics and block full promotion.

## 7.2 — Build the reviewed benchmark

The proposed design is 80 questions, 50 development and 30 unseen. These counts are targets. Use existing reviewed splits if they already exist. Never move a question used for debugging into unseen evaluation.

| Primary type | Development | Unseen |
|---|---:|---:|
| Native text | 7 | 4 |
| Native tables | 8 | 5 |
| Charts | 8 | 5 |
| Scanned annexure | 6 | 4 |
| Maps | 3 | 2 |
| Cross-report comparison or calculation | 7 | 4 |
| Conflict or revision | 5 | 3 |
| Unsupported | 6 | 3 |
| **Total** | **50** | **30** |

Use one primary type and optional secondary tags. Reallocate unavailable categories before testing and document why. Never invent map questions if no relevant maps exist. Assign all practice questions and the five earlier regression pages' known facts to development. Group paraphrases, translations, shared fact combinations and variants of the same calculation in the same split.

### Four-member review workflow

1. **Member 1** inventories the accessible pages, proposes development questions and records exact source spans.
2. **Member 2** checks chart labels, table headers, scan legibility, printed pages and bounding boxes against the PDFs.
3. **Member 3** develops the evaluator using development data and synthetic fixtures only.
4. **Member 4** maintains the sealed split, coordinates independent review and runs the frozen candidate. Resolve disagreements before scoring.

Store runtime questions as ID and text only. Keep gold labels in a separate evaluator-only location. Use the Phase 6 required_groups format. Within a group, any alternative is acceptable. Within an alternative, every reference is required. Annotate acceptable source-page groups separately using document, edition and physical page. For calculations include every operand. For revisions include both values, qualifiers and editions. Define which reviewed regions are acceptable for highlights.

An unsupported label requires a documented search across the complete intended collection and a second reviewer. If coverage is incomplete, mark the case unresolved. Do not convert unresolved questions to negatives. Keep gold answers and evidence IDs out of indexes, runtime prompts and routing logic.

**Acceptance** — Validate counts, unique IDs, family separation, reviewer status, gold alternatives and source links. Every unsupported case has a review record. Lock split hashes before comparison. If any target is unmet, state the actual coverage and label the evaluation pilot or pending.

## 7.3 — Register the experiment before scoring

Use this as a safe starting configuration. Choose an actual Phase 6 baseline ID before a full run. A null path permits synthetic checks only.

```json
{
  "mode": "preview",
  "phase6_eligible": null,
  "baseline_id": null,
  "split": "development",
  "allow_network": false,
  "allow_ocr": false,
  "allow_holdout": false,
  "publish": false,
  "cutoffs": [1, 3, 5, 10],
  "primary_metric": "all_evidence_at_5",
  "bootstrap_seed": 42,
  "bootstrap_draws": 2000
}
```

Proposed primary metric is All-evidence@5 because a comparison can fail when one of two reports is missing. Report page accuracy, evidence coverage, per-type regressions and P95 latency alongside it. Freeze the cutoff, candidate list, routing rules, tie policy and any user-defined memory or latency limits before opening unseen data. Never invent a required accuracy percentage.

| Experiment | Vary | Keep fixed |
|---|---|---|
| Chunking | Compatible eligible chunkers | Same encoder and search settings |
| Embedding | Phase 5 dense candidates | Same chunks and source scope |
| Retrieval | BM25, dense, visual, text RRF, multimodal RRF | Same questions and final budget |
| Query planning | Direct, decomposition, multi-query, bounded multi-hop | Same retrieval configuration and declared call caps |
| Reranking | None, Qwen, visual MaxSim | Identical compatible shortlists |
| Routing | Fixed pipeline versus question-dependent selection | Same development questions and end-to-end budget accounting |

Compare only combinations that were actually executed. If saved traces cannot support a comparison, record it as pending. Request a separate Phase 6 run for missing experiments. Do not trigger a paid service from the evaluator.

**Acceptance** — Each result names its control, changed variables, denominator and scope. Only compare rankings at a common granularity. Page-only hits cannot receive region or cell credit.

## 7.4 — Compute metrics from saved results

Join predictions to reviewed labels by question ID after retrieval. Recompute metrics independently of the Phase 6 summaries. Explain discrepancies before trusting either result.

| Metric | Definition |
|---|---|
| Hit@K | Fraction of answerable questions with any relevant result in the first K |
| Precision@K | Unique relevant results divided by K, counting unused slots as misses |
| Recall@K | Unique relevant IDs found divided by relevant IDs at the same granularity |
| MRR@K | Mean reciprocal first relevant rank, with zero for misses |
| nDCG@K | Discounted relevance divided by ideal discounted relevance using the same reviewed grades |
| Page hit@1 | First primary document-page pair matches an acceptable source |
| All-pages@K | Every required page group has a complete alternative within the first K distinct pages |
| Fact coverage@K | Mean fraction of required fact groups satisfied by the first K chunks |
| All-evidence@K | Fraction of answerable questions with every fact group satisfied by the first K chunks |
| Highlight readiness | Fraction of reviewed required regions with a matching linked box at the requested precision |
| Unsupported diagnostics | Empty results, technical failures and score distributions on independently reviewed negatives |

Count only references actually returned or explicitly attached as supporting context. A matching page with an unrelated cell gets page credit only. Report direct and expanded coverage separately. For missing predictions and technical failures, count answerable cases as misses and retain a distinct failure flag. Exclude unsupported cases from positive retrieval metrics. Return unavailable for an empty denominator.

Report raw counts alongside each rate, both overall and by primary type. Use a paired bootstrap over question families on development data to show uncertainty in differences. Resample the same families for both candidates, recompute the metric difference and report the 2.5th and 97.5th percentiles. Record the seed, number of draws and independent family count. Use descriptive counts for tiny groups. Do not imply a reliable winner from a small observed difference.

### Reference Python implementation

The caller must validate each reference against the pinned evidence store. This helper scores required evidence groups, not page labels or generated answers.

```python
from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil, isfinite

Group = Sequence[Sequence[str]]


@dataclass(frozen=True)
class Coverage:
    found: int
    required: int

    @property
    def complete(self) -> bool:
        return self.found == self.required


def score_groups(hits: Sequence[Sequence[str]], groups: Sequence[Group],
                 k: int) -> Coverage | None:
    """Return None for reviewed negatives with no required evidence."""
    if type(k) is not int or k < 1:
        raise ValueError("k must be a positive integer")
    if not groups:
        return None
    retrieved = {ref for hit in hits[:k] for ref in hit}
    found = 0
    for group in groups:
        if not group or any(not option for option in group):
            raise ValueError("incomplete gold labels")
        found += any(set(option) <= retrieved for option in group)
    return Coverage(found, len(groups))


def all_evidence_rate(scores: Sequence[Coverage | None]) -> float | None:
    positives = [score for score in scores if score is not None]
    if not positives:
        return None
    return sum(score.complete for score in positives) / len(positives)


def nearest_rank_ms(samples: Sequence[float], quantile: float) -> float | None:
    if not 0 < quantile <= 1:
        raise ValueError("invalid quantile")
    if any(not isfinite(x) or x < 0 for x in samples):
        raise ValueError("invalid latency")
    if not samples:
        return None
    return sorted(samples)[ceil(len(samples) * quantile) - 1]
```

### Offline smoke tests

```python
groups = [[["old_cell", "header"], ["old_sentence"]], [["revised_cell"]]]
hits = [["old_cell"], ["header"], ["revised_cell"]]
assert score_groups(hits, groups, 1) == Coverage(0, 2)
assert score_groups(hits, groups, 2) == Coverage(1, 2)
assert score_groups(hits, groups, 3) == Coverage(2, 2)
assert score_groups([["old_sentence", "revised_cell"]], groups, 1).complete
assert score_groups([["page_only"]], groups, 5) == Coverage(0, 2)
assert score_groups([], [], 5) is None
assert all_evidence_rate([None]) is None
assert all_evidence_rate([score_groups([], groups, 5), Coverage(2, 2), None]) == 0.5
assert nearest_rank_ms(list(range(1, 101)), 0.95) == 95
assert nearest_rank_ms([], 0.50) is None
```

**Acceptance** — Compare helper outputs with hand-calculated fixtures. Include repeated IDs, alternate supports, one missing operand, page-only hits, zero positives, corrupt labels, a missing prediction and a failed retrieval. All deterministic checks must pass.

## 7.5 — Measure resource use and explain errors

Reuse measured Phase 6 telemetry. Time spent reading a JSONL file is evaluator time, never search latency. If a metric was not captured, mark it unavailable. If fresh local performance trials are separately enabled, pin hardware, concurrency, batch size, model versions and query order.

- Separate cold start, warm uncached queries and response-cache hits. Record sample counts and P50/P95 wall time per original question including routing, subqueries and reranking.
- Record peak process RAM, device memory, index bytes, throughput, model load time, branch calls, retry counts and actual recorded API usage. Never estimate credits from page count.
- Compare paired outcomes. Count both correct, both missed, improved and regressed cases. Inspect each regression before recommending a change.

| Failure observed | First stage to inspect |
|---|---|
| Source page never processed | Phase 1 inventory or Phase 2 extraction |
| Wrong numeral, missing row or legend | Phase 2 extraction and Phase 3 verification |
| Correct fact separated from its header | Phase 4 chunking |
| Source evidence missing from index | Phase 5 coverage or overflow handling |
| Evidence present but absent from shortlist | Phase 6 retrieval, filters or query plan |
| Right source falls below K after reranking | Phase 6 reranker |
| Answer unsupported despite correct evidence | Later Phase 8–10 evaluation |

**Acceptance** — Attribute each reviewed development miss to a stage or mark it unresolved. Preserve all failures in the denominator. Do not edit gold answers just to improve a metric.

## 7.6 — Compare a global pipeline with a router

First report one configuration used for every question. Then test a versioned router using only the runtime question text and available index capabilities. Example rules may prioritize visual search for explicit figure requests or decomposition for comparisons. Unknown cases fall back to the global configuration. Preserve query language, report scope and years.

A router that sees the gold question type is an oracle diagnostic only. It cannot be recommended for production. If route rules were tuned on development data, use grouped out-of-fold predictions for a fairer development comparison. Do not simulate a router using per-question best results. A trace replay can estimate retrieval coverage when the selected route is fully represented. It cannot establish real routing latency without instrumented execution.

Build the following comparison table from measured results. Leave missing values unavailable.

| Candidate | Scope | All-evidence@5 | Page hit@1 | Chart and scan misses | P95 ms | Peak RAM/VRAM | Regressions |
|---|---|---|---|---|---|---|---|
| Global baseline | Pending | — | — | — | — | — | — |
| Fixed alternative | Pending | — | — | — | — | — | — |
| Runtime router | Pending | — | — | — | — | — | — |

**Acceptance** — Every routed choice can be reproduced from runtime inputs. Every route has a compatible pinned branch and fallback. Describe the accuracy, cost and complexity trade-off. Present a recommendation without activating it.

## 7.7 — Freeze and evaluate once

1. Save a development comparison report. Record a single proposed candidate and any predeclared baseline before opening unseen data. Freeze configuration hashes, scoring code, candidate IDs and split version.
2. Keep the unseen split disabled in the default CLI. A designated evaluator starts a separate explicit holdout job only after the proposal is frozen. Use the Phase 6 runner on question text only. Join labels after predictions are committed. Never send gold answers to a planner.
3. If the selected configuration needs an unavailable hosted planner, mark that evaluation pending. Do not silently switch the pipeline or use credits.
4. Record the holdout run in a durable ledger keyed by split version. Resume an interrupted run only with the exact same frozen specification and completed predictions intact. Block repeat tuning runs.
5. Report unseen results separately. If the proposal fails and changes are made after inspecting errors, retire that split for tuning and obtain fresh reviewed unseen questions for a new unbiased test.

**Acceptance** — No holdout access during development. The evaluated fingerprint must match the frozen proposal. A partial, leaked or reused split cannot be described as a fresh final benchmark.

## 7.8 — Approval and Phase 8 handoff

Produce a human-readable recommendation and a machine-readable proposal. Never auto-select the highest metric or write an active configuration during evaluation.

```json
{
  "status": "awaiting_user_approval",
  "candidate_id": null,
  "snapshot_hash": null,
  "configuration_hash": null,
  "report_hash": null,
  "holdout_status": "pending",
  "approval_reference": null
}
```

A real proposal must fill all identity and report fields. Present the user with the exact candidate ID, coverage, remaining failures, cost and alternatives. Require explicit approval of that version. If approval is absent, stop publication and leave any existing approved file untouched. Do not fabricate an approval reference.

After approval, verify the hashes again and atomically publish the approved configuration. Include the full chunker, index paths, document scope, query transformations, router and fallback rules, filters, retrieval depths, fusion, reranking, model revisions and runtime limits. Phase 8 loads only the approved artifact. Any material change requires renewed evaluation and approval. Keep the previous version for rollback.

### What this phase can establish

| Hackathon criterion | Weight | Phase 7 evidence |
|---|---:|---|
| Answer accuracy | 45% | Retrieval coverage only. Score generated answers after Phase 10. |
| Correct page | 25% | Candidate page accuracy. Verify final citations after generation. |
| Refusal and conflict handling | 15% | Negative diagnostics and both-source coverage. Score final decisions later. |
| Highlighted demo | 15% | Source geometry readiness. Verify actual rendered highlights in the frontend. |

Do not compute a hackathon total from retrieval metrics. After Phases 8–10, run a separate end-to-end evaluation of the required answer JSON, numeric accuracy, units, faithful claims, citation accuracy, refusal F1, conflict F1, both reported values and visible highlights. Reserve fresh questions if the retrieval holdout informed further development.

**Acceptance** — The report distinguishes tested, pending and failed checks. No unauthorized promotion, missing dependency or scope mismatch. A pilot can progress to isolated integration testing but cannot be labeled production-approved.

## Folder structure and coding standards

Extend the existing Phase 6 evaluation package. Reuse its metric definitions and test them against independent reference examples.

```text
configs/evaluation.json
src/evaluation/
  contracts.py            # Typed records and validation
  registry.py             # Phase 6 candidate discovery and hashes
  splits.py               # Family grouping and leakage checks
  retrieval_metrics.py    # Reuse Phase 6 metrics
  coverage.py             # Alternative evidence and page groups
  compare_retrieval.py    # Paired comparisons and regressions
  uncertainty.py          # Grouped bootstrap
  resources.py            # Measured telemetry only
  routing_audit.py        # Runtime route checks
  holdout.py              # Frozen evaluation and resume ledger
  reports.py              # Markdown, CSV and JSON
  approval.py             # Explicit publication only
  cli.py                  # Separate commands for each operation
tests/evaluation/
  fixtures/
  test_splits.py
  test_metrics.py
  test_routing.py
  test_holdout.py
  test_approval.py
  test_recovery.py
data/phase_07/
  previews/
  development/<snapshot>/<run_id>/
    registry.json
    protocol.json
    comparison.csv
    regressions.jsonl
    report.md
    proposal.json
  restricted/<split_version>/
    gold.jsonl
    ledger.json
    holdout_report.md
  approved/<configuration_hash>/config.json
  CURRENT
```

Enforce real access restrictions on the restricted directory. A directory name alone provides no isolation. Keep gold data outside any retrieval or indexing roots. Use pure typed metric functions, separate I/O, explicit exceptions and deterministic ordering. Write temporary files on the destination filesystem and replace atomically. Lock the ledger during holdout jobs. Keep raw queries, answers and credentials out of ordinary logs.

## Antigravity prompts

Run in order. The first four prompts can be completed offline. The last two separate evaluation from publication.

### A — Audit only

> Read this Phase 7 guide. Inspect existing Phase 6 development outputs, eligible combinations, trace schemas, actual corpus coverage and available development labels. Report paths, counts, limitations and reusable code. Do not open unseen questions or labels. Do not modify files, launch inference, call APIs, submit Chandra jobs or rebuild earlier stages. State whether the available evidence supports a pilot or full development benchmark.

### B — Build the benchmark contracts

> Implement sections 7.1–7.3 using the existing package layout. Add typed validators for questions, gold alternatives, page keys, family IDs and experiment manifests. Separate runtime and evaluation inputs. Add a synthetic preview fixture and a template for human review. Use actual question counts. Never create fictional reviewed questions, pad a split or expose hidden labels. Test duplicate IDs, leaked families, invalid source references, incomplete coverage and unverified negatives. Run tests and report changed files.

### C — Implement and validate scoring

> Implement sections 7.4–7.5 with reusable pure functions. Reuse Phase 6 scoring where compatible. Independently verify group coverage, page matches, MRR, nDCG, precision, recall and nearest-rank latency on hand-calculated examples. Add paired family bootstrap, per-type denominators, technical failure handling and a regression ledger. Test identical pages in different reports, alternate valid evidence, missing headers, duplicate hits and zero denominators. Never count evaluator runtime as retrieval latency. Run tests, lint and type checks. Report actual results and pre-existing issues.

### D — Run the offline comparison

> Use only available development traces. Compare matched chunking, embedding, retrieval, planning and reranking variants. Compare fixed and runtime-routed configurations using observable question text only. Report missing trials, regressions, measured costs, paired differences and limitations. Produce a Markdown report, CSV and proposal with status awaiting_user_approval when evidence supports it. Keep unmeasured values null. Do not run the holdout, activate any configuration or make external requests.

### E — Implement the isolated holdout runner

> Implement section 7.7 with an explicit execution flag, frozen hashes, separate runtime inputs, a locked ledger and interruption recovery. Test it using synthetic data only. Demonstrate that development commands cannot read the restricted split and that a changed candidate cannot reuse the same holdout. Leave real holdout execution disabled until the proposal is frozen and the designated evaluator invokes the job. Report exact local commands for the implemented CLI.

### F — Prepare the approval and handoff mechanism

> Implement section 7.8 and test with temporary synthetic artifacts. Require the exact approved candidate, matching hashes, valid benchmark scope and a real external approval record before publishing. Reject stale or missing approval. Preserve the previous version on error. Show the user a concise comparison and recommendation. Do not create a real approval record, overwrite CURRENT or start Phase 8 without explicit user approval.
