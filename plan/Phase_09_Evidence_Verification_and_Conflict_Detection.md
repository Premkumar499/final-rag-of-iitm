# Phase 9 — Evidence verification, numerical calculation and conflict detection

**Purpose** — Decide which facts Phase 10 may use, calculate only from verified operands, and preserve both sources when reports disagree or explicitly revise a figure.

**Order** — Validate the Phase 8 handoff → resolve original evidence → verify each fact → classify relationships → retry missing evidence once if eligible → calculate supported operations → audit citations → hand off to Phase 10.

**Resources** — CPU, Python and existing local artifacts. No new OCR, database, GPU, LLM or API key is needed for the deterministic verifier. Development defaults to offline replay. A live retrieval retry must use the existing Phase 8 policy and could involve a configured hosted planner. Never invoke Chandra or start extraction here.

Start with Prompt A at the end. This guide defines implementation and acceptance tests. It does not certify the report collection.

## 9.1 — Validate the incoming handoff

Reuse the Phase 8 typed contract. The example in section 8.7 is a partial illustration, so inspect the actual full schema before implementing the adapter.

| Read from Phase 8 | Check before use |
|---|---|
| schema_version, trace ID, question_id | Supported version, unique request and correct trace |
| Snapshot and approved configuration hash | Same Phase 7 approval and evidence snapshot used throughout |
| Plan, facts, operation and operand_order | Unique fact IDs, explicit scope, complete operand references and supported operation |
| Bundles and citations | Every linked ID exists and resolves to the original verified source |
| State, missing_fact_ids and omission reasons | Distinguish missing support from context overflow or technical failure |
| Retry history, deadline and remaining calls | One shared recovery budget across Phases 8 and 9 |

Use a strict adapter for older formats. Never fabricate a missing field. Reject unknown versions or a changed approval as a technical error. A malformed handoff cannot establish that the reports lack the answer.

**Evaluate** — Replay the partial Phase 8 demo with only the original ₹40 crore estimate. The revised figure is missing. Assert that the verifier produces no difference and never assumes zero. Test duplicate fact IDs, an unknown citation, a stale hash and an unsupported schema.

**Accept** — Invalid contracts fail before calculation. Preview artifacts cannot enter a live response.

## 9.2 — Verify each claim against local evidence

Resolve each citation through Phase 3 ready records and the pinned Phase 4 links. Read the underlying observation and its supporting context. The retrieved summary and relevance score cannot prove a figure.

1. Check the document ID, original filename, edition, physical PDF page, printed page label and source hash.
2. Check the claim's entity, geography, metric, period, unit, currency, scale and qualifier. Match only applicable dimensions. Never treat an unknown required dimension as a wildcard.
3. Require a direct link between the displayed value and its evidence. Preserve original display text and normalized decimal strings separately.
4. For text, require the supporting sentence and any qualifier or footnote. For a table, require the cell, row, column and applicable header chain. For a chart, require the series, category, period, axis unit and supported value. For a map, require the location and legend category or range.
5. Verify all referenced boxes against the pinned PDF dimensions and orientation. Preserve top-left PDF points and actual precision. Keep a separate box and page for each header, label or note. Never invent an exact cell highlight from a page hit.
6. Keep distinct report editions and counterevidence. Deduplicate repeated references to the same observation without treating multiple overlapping chunks as independent confirmation.

### Handling extraction gaps without GPU or credits

| Upstream condition | Phase 9 action |
|---|---|
| Confirmed blank separator with an audit reason | Exclude it from evidence. Preserve its original page number in inventory. |
| Partially extracted page | Use only independently verified regions already eligible under Phase 3. Keep missing regions excluded. |
| Unresolved formula | Do not reconstruct the equation from neighboring values. Search for an independently verified equivalent statement if permitted. |
| Pending OCR review | Exclude the observation. Record the evidence ID and reason for later review. |
| Page-only visual hit | Use it as a search lead. It cannot establish an exact numeric value. |
| Missing asset or changed source hash | Report an integrity error. Do not mark the question unsupported. |

A previously reported blank-page audit does not authorize the verifier to relabel failed pages. Use committed upstream statuses only. An incomplete collection cannot justify a claim that no report contains the answer.

**Evaluate** — Mutate one dimension at a time in a valid fixture. Swap years, units, report editions, chart legends and physical pages. Insert review-only evidence and an unresolved formula.

**Accept** — Every critical mutation is detected. Zero unverified observations enter approved claims. Report rejected IDs and actionable reasons.

## 9.3 — Classify agreement, comparisons, revisions and conflicts

Compare observations only after checking their scope. Preserve every supported value and its sources. Use the requested comparison dimensions to distinguish an intended difference from a disagreement.

| Situation | Internal relation | Action |
|---|---|---|
| Same scope, equivalent amounts after exact scale conversion | agreement | Keep one normalized value and all supporting citations. |
| Different years or entities explicitly requested | comparison | Show separate facts and calculate only if requested. |
| Same year but budget estimate versus actual spending | different_basis | Keep labels. Never claim an unexplained contradiction. |
| Original and revised estimates explicitly linked by the reports | revision | Preserve both values, revision evidence and edition order. |
| Same entity, period, metric, basis and comparable units with incompatible values | conflict | Include all supported alternatives. Never choose the newest automatically. |
| Missing basis, uncertain currency or unclear period | unresolved_scope | Seek clarification or missing evidence. Do not declare conflict. |
| Different displayed precision with an evidenced rounding explanation | rounding_compatible | Preserve both displays and precision. Avoid claiming exact equality. |

Publication date alone does not establish revision. Require an explicit revision label or a verified supersession statement that identifies the original measure and relevant period. Record the supporting citation. Distinguish the report publication year from the year the value describes.

Use exact equality after documented scale conversions. Do not apply a universal percentage tolerance. If different precision could explain the difference but the rounding basis is unknown, mark precision unresolved. Never average conflicting values. With three or more sources, group equivalent amounts and preserve each distinct alternative and all citations.

**Worked examples with synthetic values**

- ₹40 crore and ₹400 million are equivalent when the currency and scope match.
- An explicitly revised figure of ₹46 crore following ₹40 crore is a revision. The increase is ₹6 crore if the question asks for it.
- ₹40 crore and ₹46 crore for the same measure and basis, without a revision explanation and with matching precision, are conflicting observations. A request for one uncontested value cannot be satisfied by selecting one.
- A rise from 8% to 10% is 2 percentage points. Relative growth is 25%. Use the operation requested.

**Evaluate** — Test all rows above, reversed document order and three reports where two agree. Verify that changing retrieval rank never changes a relationship or silently drops a minority value.

**Accept** — All reviewed relation fixtures match expected labels. Every revision and conflict includes both values and their own citation paths. No undocumented latest-value preference.

## 9.4 — Recover missing support through Phase 8

Use the shared retry controller. Never instantiate a second retrieval loop.

1. Identify the missing fact and reason, such as missing_header, wrong_period or missing_second_report.
2. Retry only when the Phase 7 policy permits it, retry_count is zero, a different approved search is available and the shared deadline and call budget allow it.
3. Atomically consume the single retry allowance before dispatch. Preserve existing supported facts, report constraints and snapshot.
4. Ask Phase 8 to retrieve, repack and return the updated handoff. Recheck the contract and every changed reference. Stop if the evidence set does not improve.
5. Never search repeatedly to remove a valid disagreement. Do not retry arithmetic errors or malformed contracts. A token overflow belongs to the Phase 8 packer.

Offline mode uses a mock callback. If live retrieval is disabled, record retry_unavailable. Missing evidence after the allowed recovery produces insufficient_support, with a specific reason. Technical failure stays separate.

**Evaluate** — Simulate successful recovery, an exhausted budget, two simultaneous callbacks, unchanged evidence and a changed snapshot.

**Accept** — At most one shared retrieval retry per request. No duplicate calls, source drift or loss of the first report.

## 9.5 — Calculate only from verified operands

Use Python Decimal from canonical strings. Reuse Phase 3 parsing. Do not use floats, arbitrary expression evaluation or an LLM for arithmetic. Allow only named operations with explicit operand roles.

| Operation | Rule | Block when |
|---|---|---|
| Direct lookup | Return the original supported figure | Multiple unresolved alternatives |
| Sum | Add compatible, non-overlapping components | Duplicates, subtotal plus its children or overlapping scopes |
| Difference | First operand minus second in Phase 8 operand_order | Direction unclear or incompatible units |
| Relative change | (new − baseline) / baseline × 100 | Baseline zero or negative without an explicit policy |
| Percentage-point change | New percentage minus old percentage | Inputs are not both percentages |
| Share | Part / whole × 100 | Whole is nonpositive or the part-to-whole relationship is unsupported |
| Ratio | Numerator / denominator | Denominator zero or requested basis unclear |

Normalize only compatible scales. One lakh is 100000 base units, one crore is 10000000 and one million is 1000000. A currency conversion needs a supported exchange rate, period and approved operation. Exclude it from the baseline. Never convert a fiscal year into a calendar year.

Before arithmetic, prove each operand is uniquely determined for its role. An explicit original-versus-revised comparison can be calculated when both roles are clear. If one role has conflicting values, stop that calculation. Missing data is not zero.

Record original values, normalized values, scale factors, ordered fact IDs, unit, formula name, calculation precision, unrounded working result, final display and every operand citation. Use a declared precision and rounding policy. Preserve input precision and round only the displayed result. Never claim the calculated result was printed on a source page.

### Reusable Python reference functions

The caller must verify semantic compatibility, observation identity, duplicate components and currency before invoking these helpers. This example covers exact scale normalization and selected binary operations. It deliberately rejects unsupported operations.

```python
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

SCALES = {
    "base": Decimal("1"),
    "lakh": Decimal("100000"),
    "million": Decimal("1000000"),
    "crore": Decimal("10000000"),
}


def normalize_amount(raw: str, scale: str) -> Decimal:
    """Read a finite canonical decimal from Phase 3 without display symbols."""
    if not isinstance(raw, str) or not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", raw):
        raise ValueError("invalid_decimal")
    if scale not in SCALES:
        raise ValueError("unknown_scale")
    with localcontext() as ctx:
        ctx.prec = max(50, len(raw) + 10)
        return Decimal(raw) * SCALES[scale]


def calculate(operation: str, first: Decimal, second: Decimal, unit: str):
    """For change operations, first is new and second is the baseline."""
    if not all(isinstance(x, Decimal) and x.is_finite() for x in (first, second)):
        raise ValueError("invalid_operand")
    if not unit:
        raise ValueError("missing_unit")
    with localcontext() as ctx:
        ctx.prec = 50
        if operation == "difference":
            if unit == "percent":
                raise ValueError("specify_percent_change_type")
            return first - second, unit
        if operation == "relative_change":
            if second <= 0:
                raise ValueError("unsupported_baseline")
            return (first - second) * Decimal(100) / second, "percent"
        if operation == "percentage_points":
            if unit != "percent":
                raise ValueError("expected_percent")
            return first - second, "percentage_points"
        if operation == "ratio":
            if second == 0:
                raise ValueError("zero_denominator")
            return first / second, "ratio"
        raise ValueError("unsupported_operation")


def display_decimal(value: Decimal, places: int = 2) -> str:
    """Example display policy. Apply only after final calculation."""
    if type(places) is not int or not 0 <= places <= 12 or not value.is_finite():
        raise ValueError("invalid_display")
    with localcontext() as ctx:
        ctx.prec = max(50, value.adjusted() + places + 3)
        shown = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        return format(abs(shown) if shown == 0 else shown, "f")
```

For production, define supported numeric ranges and reject inputs outside those ranges. Trap unintended rounding during exact addition and subtraction. Record inexact division separately. Do not assume the example's two display places apply to every indicator.

### Offline smoke tests

```python
D = Decimal
assert normalize_amount("40", "crore") == normalize_amount("400", "million")
assert normalize_amount("1008558", "crore") == D("10085580000000")
assert calculate("difference", D("46"), D("40"), "INR crore") == (D("6"), "INR crore")
assert calculate("difference", D("40"), D("46"), "INR crore")[0] == D("-6")
assert calculate("relative_change", D("10"), D("8"), "percent")[0] == D("25")
assert calculate("percentage_points", D("10"), D("8"), "percent")[0] == D("2")
assert display_decimal(D("1.005")) == "1.01"
assert display_decimal(D("-0.001")) == "0.00"
for operation, first, second, unit in [
    ("relative_change", D("1"), D("0"), "INR"),
    ("ratio", D("1"), D("0"), "tonnes"),
    ("percentage_points", D("10"), D("8"), "INR"),
    ("difference", D("NaN"), D("1"), "INR"),
]:
    try:
        calculate(operation, first, second, unit)
    except ValueError:
        continue
    raise AssertionError("unsafe calculation accepted")
```

**Acceptance** — Hand-check every supported operation, operand reversal, Indian scales, real zero, missing value, negative change, repeated components and incompatible units. All critical arithmetic fixtures pass. No blocked calculation emits a number.

## 9.6 — Package the Phase 10 handoff

The internal verification result is richer than the hackathon answer JSON. Preserve all source references internally even if an export adapter later needs a compact representation.

| Internal state | Phase 10 behavior |
|---|---|
| verified | Answer only from approved facts and calculations. |
| revision | Show both values and label original and revised. For a revision comparison use conflict status with a revision explanation. |
| conflict | Show every supported alternative and cite each source. Never silently pick one. |
| insufficient_support | Refuse the unsupported request. Explain the specific gap without claiming universal absence. |
| needs_clarification | Ask the narrow unresolved question in chat. For fixed batch output use refuse with the reason. |
| calculation_blocked | Explain why the requested number cannot be established. Do not guess. |
| technical_error | Return an operational error for recovery. Do not score it as a correct refusal. |

The revision-to-conflict mapping is a proposed convention for the three-status export. Keep revision distinct internally. When a question asks only for a clearly specified revised figure, answer that scoped fact and retain the prior figure as labeled context.

### Synthetic revision example

These fictional documents and coordinates illustrate the schema only. The revised source explicitly identifies the prior estimate. The final difference is derived from two cited values.

```json
{
  "schema_version": "9.1",
  "question_id": "demo-01",
  "state": "revision",
  "facts": [
    {"fact_id":"original","amount":"40","unit":"INR crore","qualifier":"original","citation_ids":["S1"]},
    {"fact_id":"revised","amount":"46","unit":"INR crore","qualifier":"revised","citation_ids":["S2"]}
  ],
  "relation": {"type":"revision","support_ids":["S2"]},
  "calculation": {
    "operation":"difference",
    "operand_order":["revised","original"],
    "result":"6",
    "unit":"INR crore",
    "citation_ids":["S2","S1"]
  },
  "citations": {
    "S1":{"document_id":"report-a","filename":"report-a.pdf","edition":"original","evidence_id":"e1","pdf_page":6,"printed_page":"95","bbox":[40,112,250,135],"bbox_space":"pdf_points_top_left","precision":"region"},
    "S2":{"document_id":"report-b","filename":"report-b.pdf","edition":"revised","evidence_id":"e2","pdf_page":9,"printed_page":"102","bbox":[42,120,270,148],"bbox_space":"pdf_points_top_left","precision":"region"}
  },
  "missing_fact_ids": [],
  "retry_count": 1
}
```

In the full artifact include the trace ID, snapshot, configuration hash, metric, entity, period, original display values, verification reasons and calculation policy. Derive citation IDs from validated evidence. Never accept generated citations. A blocked state must contain no unsupported calculation.

**Acceptance** — Every asserted number links to one or more verified observations or a reproducible calculation. Every conflict and revision preserves both source paths. All highlight references resolve against the frozen page assets.

## 9.7 — Project structure and operational safeguards

Extend existing modules and reuse the Phase 8 retry controller. Keep the verifier separate from the API layer.

```text
configs/verification.json
src/verification/
  __init__.py
  contracts.py        # Typed handoff, fact and decision contracts
  sources.py          # Immutable evidence and geometry resolution
  scope.py            # Metric, entity, year, unit and basis matching
  relations.py        # Agreement, comparison, revision and conflict
  arithmetic.py       # Named Decimal operations
  recovery.py         # Phase 8 callback adapter only
  decisions.py        # Deterministic routing rules
  pipeline.py         # Orchestration
  evaluation.py       # Offline development metrics
tests/verification/
  fixtures/
  test_contracts.py
  test_sources.py
  test_scope.py
  test_relations.py
  test_arithmetic.py
  test_recovery.py
  test_handoff.py
data/phase_09/
  previews/
  runs/<snapshot>/<trace_id>/
    verification.json
    calculation_trace.json
    handoff.json
  evaluation/
    metrics.json
    failures.jsonl
    report.md
```

Use typed functions, immutable input records, explicit error codes and pure arithmetic. Inject the evidence store, clock and retry callback. Never scan unrelated local files or accept user-provided paths. Store only essential IDs and reason codes in routine logs. Write trace artifacts atomically under restricted local paths. Include the policy version and snapshot in cache keys. Replaying a completed request must not spend another retry.

**Evaluate** — Test interrupted writes, concurrent requests, a changed policy version and corrupted evidence. **Accept** when identical fixtures reproduce identical decisions, incomplete files are never published and failures remain distinguishable from insufficient evidence.

## 9.8 — Evaluation and release criteria

Use reviewed development questions and synthetic negative tests. Keep the unseen benchmark sealed. The following earlier regression cases are expected checks, not fresh verification of the PDFs.

| Report | Physical page | Verify |
|---|---:|---|
| es2024-25_money_prices_ORGANIZER-MODIFIED.pdf | 54 | IV.12 onion and IV.13 tomato retain separate years, units and series. |
| annexure_scanned.pdf | 6 | The 535 mm provision is separate from the 360 mm Existing entry. |
| cag_report08_vivad_se_vishwas_p1-150.pdf | 98 | ₹10,08,558 crore retains the correct date, header and Indian number grouping. |
| es2023-24_state_economy_external.pdf | 61 | FY23 trade retains USD and million. Do not reinterpret it as INR. |
| kerala_budget_speech_2026-27.pdf | 120 | Verify ₹32 crore and ₹95.85 crore separately. Only for an explicit sum of these distinct allocations, expect ₹127.85 crore. |

Add reviewed cases for same-scope conflicts, explicit revisions, ambiguous rounding, incompatible periods, unsupported queries and missing operands. Label synthetic cases separately from real reports.

| Measure | Calculation or proposed gate |
|---|---|
| Verification precision | Supported accepted claims divided by all accepted claims |
| Verification recall | Correctly accepted required claims divided by all reviewed required claims |
| Arithmetic accuracy | Correct result, sign and unit divided by all eligible calculation questions. Count missed calculations as misses. |
| Conflict and revision F1 | Report precision, recall and F1 separately for each relation using reviewed labels. |
| False acceptance | Unsupported claims accepted divided by all reviewed unsupported candidates |
| Source completeness | Required operand and alternative citations present divided by all required citations |
| Recovery | Shared retry count never exceeds one. Report recovered and unresolved cases separately. |
| Performance | Report CPU time, wall-clock P50/P95, peak RAM, local cache hits and actual external calls. |

Report numerator, denominator and unavailable categories. If precision and recall are defined, use F1 = 2TP / (2TP + FP + FN) when its denominator is positive. Treat missing measurements as pending. Compare Phase 8 candidate availability with Phase 9 decisions to separate retrieval misses from verification mistakes.

**Proposed critical gates** — All deterministic tests pass, no known unsupported claim is accepted in the critical fixtures, every calculation is reproducible, all returned citations resolve, every reviewed revision or conflict retains both values, and offline tests make zero network calls. Report any unverified PDF cases explicitly. Do not infer production accuracy from sample tests alone.

## Antigravity development prompts

Run in order. Start with A. Keep all execution offline unless a separate live configuration explicitly enables the Phase 8 retrieval adapter.

### A — Read-only audit

> Inspect the actual Phase 8 handoff, Phase 7 approval, Phase 3 ready evidence and existing arithmetic, provenance and retry code. Report schema fields, paths, available development fixtures, incomplete regions and compatibility issues. Find the pending-review boundary and how page statuses were committed. Do not modify files, open unseen labels, call an API, rerun extraction or change any approval.

### B — Implement evidence verification

> Implement sections 9.1–9.2 using typed Python functions and reusable project helpers. Validate ownership of every citation, edition, entity, metric, period, scale, qualifier and geometry. Read only approved evidence. Add tests for swapped headers, a wrong chart series, a physical versus printed page mismatch, an unresolved formula and a pending OCR region. Explain each rejection through a stable reason code. Preserve earlier phases unchanged.

### C — Implement relationship classification and recovery

> Implement sections 9.3–9.4. Group comparable observations without merging distinct editions. Require explicit revision evidence. Distinguish comparisons, different bases, rounding uncertainty and real conflicts. Retain minority values. Use the existing shared Phase 8 retry controller through a mocked adapter. Test callback races, exhausted deadlines, unchanged evidence and reversed document order. No new retrieval loop or network request.

### D — Implement safe numerical operations

> Implement section 9.5 with Decimal and typed quantities. Validate supported units, currency, operand ordering, component overlap and baseline policy before arithmetic. Use a named operation registry. Reject ambiguous operations, non-finite input and missing operands. Preserve unrounded working results and source links. Test Indian scales, sums, signed changes, zero baselines, percentage points, ratios, shares, mixed currency and duplicate components. Never run arbitrary expressions.

### E — Build the Phase 10 handoff

> Implement sections 9.6–9.7. Generate the versioned verification packet and audit trail. Validate every derived result against its ordered source operands. Preserve both citations for revisions and conflicts. Keep technical failures separate from unsupported questions. Test atomic writes, stale snapshots and concurrent requests. Do not generate final prose or make frontend changes.

### F — Evaluate offline

> Run section 9.8 using synthetic fixtures and available reviewed development records. Block external calls during tests. Execute existing lint, type and unit checks. Report commands, modified paths, actual denominators, false acceptances, exact calculation mismatches, missing citations and uninspected overlays. Mark unavailable checks PENDING. Keep the unseen set sealed. Stop after the Phase 10 handoff report without changing Phase 7 approval.
