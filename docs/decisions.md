# Decisions

## M0 — Scaffold

What was built: `backend/vericlaim/` package skeleton, `pyproject.toml`, `Makefile`
(`install`, `test`, `run`, `eval`, `lint`), `.gitignore` additions, empty
`eval/`/`results/`/`docs/` directories. No business logic yet.

Deterministic vs probabilistic: entirely deterministic — there is no model or LLM call in
this milestone, nothing to classify as either.

Deviation from CLAUDE.md: the stack line recommends "Python 3.11+"; this machine's only
interpreter with the needed packages installed is 3.10.12 (`/usr/bin/python3.11` exists but
has no packages, and installing a parallel toolchain under a 2-hour budget wasn't worth the
risk). `pyproject.toml` pins `requires-python = ">=3.10"` to match reality. Nothing in this
codebase uses a 3.11-only feature, so this is cosmetic, not a correctness risk.

Jury question this invites: "Why does the repo say 3.11+ but run on 3.10?" — Answer: the
recommendation was aspirational; we verified no code depends on 3.11-only syntax, and we
optimized for a working demo over matching an unenforced version string during a 2-hour
session.

## M1 — Schemas

What was built: `backend/vericlaim/schemas.py` — `Evidence`, `EvidenceStore`, `FraudInfo`,
`ConsistencyInfo` (all three exactly matching `contracts/evidence-store.schema.json`),
`AgentResult`, `Decision` (per RESULTS_EXPECTATIONS.md's example shape, plus an
`error_states` list — the spec explicitly allows naming fields differently as long as it's
documented, so we're documenting it here), and `ErrorState` (the 5 exact names from
ARCHITECTURE.md). `backend/tests/test_schemas.py` round-trips the sample claim's
`expected-evidence-store.json` through both Pydantic and the raw `jsonschema` library, and
checks that a malformed `evidence_id` and an out-of-range `confidence` are rejected.

Deterministic vs probabilistic: entirely deterministic — these are data contracts, not
decision logic. Pydantic's `Field(pattern=...)`/`ge`/`le` constraints are what make a bad
evidence id or an out-of-[0,1] confidence a validation error instead of something that
silently flows downstream.

Jury question this invites: "How do you know your Pydantic models actually match the JSON
Schema contract, not just look similar?" — Answer: `test_sample_evidence_store_validates_with_jsonschema`
loads the real `contracts/evidence-store.schema.json`, validates the raw sample file with
`jsonschema.validate`, then independently serializes the Pydantic model back to JSON and
validates *that* against the same schema — so model and contract are checked against each
other, not just each checked against the sample in isolation.

## M2 — Ingestion + validation

What was built: `backend/vericlaim/ingest.py` loads both claim shapes in the repo — the
single-folder `data/sample-claim/claim.json` (inline policy) and
`data/synthetic-dataset/claims.json` + `policies.json` (claims reference a `policy_id`,
attachments are bare path strings resolved relative to the dataset dir, even when they point
"up" into `sample-claim/`). Every required field access goes through `_require()`, which
raises `IngestionError(ErrorState.INVALID_INPUT, ...)` instead of a bare `KeyError`; every
JSON file read goes through `_read_json()`, which does the same for a missing file or
malformed JSON. A claim whose `policy_id` doesn't resolve in `policies.json` is rejected
rather than silently carrying `policy=None` downstream.

Deterministic vs probabilistic: entirely deterministic. The only "classification" is
`classify_domain()`, a one-line membership check against `SUPPORTED_DOMAINS = {"auto"}` —
justified because `contracts/evidence-store.schema.json`'s `domain` field has exactly one
enum value. There is nothing for a zero-shot model to classify in this dataset; adding one
would just add latency and a dependency for a constant answer.

Known limitation (documented, not hidden): `_attachment_source_type()` infers an
attachment's `source_type` from its file extension and never cross-checks the claim JSON's
own declared `"type"` field. A claim lying about an attachment's type (`{"type": "pdf",
"path": "x.svg"}`) would silently get `source_type="image"` from the real extension. This is
actually the safer of the two choices (trusting file content over a caller's label), but
it's worth knowing before M3's specialist agents start relying on `source_type`.

Jury question this invites: "What happens if `claims.json` is corrupted or a claim
references a policy that doesn't exist?" — Answer: both raise `IngestionError` with
`ErrorState.INVALID_INPUT` and a message naming the bad file or id; neither crashes the
process. See `test_malformed_claims_json_raises_invalid_input_not_a_crash` and
`test_dangling_policy_id_raises_invalid_input` in `backend/tests/test_ingest.py`.

## M3 — Specialist agents

What was built: `backend/vericlaim/agents/{form,document,image}.py`. `form.run()` reads the
already-validated `RawClaim` (no file IO of its own) and emits confidence-1.0 evidences —
structured JSON has no extraction uncertainty. `document.run()` parses
`repair-estimate.txt`'s "key: value" lines against a small field table
(`Montant total TTC`, `Date du devis`, `Reference`, `Zone`); `Montant total TTC` is the one
field flagged `_CRITICAL_FIELDS` because the fraud/arbiter logic downstream can't do
anything without an amount, so a missing or unparseable amount escalates to
`ErrorState.EXTRACTION_FAILED` even though the other fields still got evidenced. `image.run()`
only handles SVG this session (a raster attachment returns `extraction_failed`, not a
crash); zone comes from a 3-entry closed keyword list matched against the SVG's own
title/desc/text, severity from a literal (not fuzzy) match on the two exact overlay colors
used by this repo's SVGs plus the absence of "aucun dommage" in the text.

Deterministic vs probabilistic: entirely deterministic/rule-based — no model call anywhere
in this milestone. The "intelligence" is closed keyword/field lookup tables, which is
honest for a dataset of exactly 3 known SVGs and one known text layout; it would not
generalize to an arbitrary photo or scanned PDF, and that's written down here rather than
implied away.

Known limitation (declared, not hidden): the zone keyword list and the two overlay hex
colors are tuned to `data/sample-claim/`'s 3 SVGs specifically. A 4th SVG using a new zone
or a different damage-overlay color needs a one-line addition to `_ZONE_KEYWORDS` /
`_RED_FILL_RE` in `image.py` — it will not silently misclassify, it returns
`extraction_failed: no known zone keyword found` instead (see
`test_image_agent_handles_unknown_zone`).

Jury question this invites: "How do you know this isn't just hardcoded to the 4 synthetic
cases?" — Answer: none of the three agents branch on `claim_id` or filename anywhere —
`form.py` has no IO at all, `document.py` keys only on the text file's own field labels, and
`image.py` keys only on zone keywords and overlay colors, which are properties of the
*image content*, not of which claim it belongs to. The reviewer subagent specifically
checked for claim_id/filename branching in this milestone and found none.

## M5 — Clause lookup + citation validator

What was built: `backend/vericlaim/contract/{chunker,retriever,citations}.py`.
`chunker.load_clauses()` regex-splits `auto-policy-synthetic.md` on its 5
`## Clause C-xx - <title>` headings (BM25/dense retrieval would be overkill for 5 known
clauses — see the 2-hour strategy at the top of PLAN.md). `retriever.select_clauses()` is a
pure function of `ContractSignals` (incident_type, coverage, evidence_complete,
contradiction_detected) → the clause ids that apply, checked in this priority order:
missing evidence (C-03, we can't assess coverage without it) → exclusion (C-02) → coverage
established, then either contradiction (C-04) or deductible (C-05). `is_collision_covered()`
is exported so the arbiter (M8) reuses the exact same coverage test rather than
re-implementing it and risking the two disagreeing.

`retriever.build_contract_evidence()` turns selected clause ids into real
`Evidence(source_type="contract", attributes.clause_id=...)` objects. This exists
specifically so the orchestrator can embed clause text into the `EvidenceStore` *before*
the arbiter ever sees it — `contract/citations.py`'s `invalid_citations()` only reads
`store.evidences`, never the contract file, which is what lets the arbiter call it without
breaking CLAUDE.md rule 1 (arbiter imports no file/IO helpers). An initial version of
`citations.py` took a separately-loaded `clauses` dict as a second argument; the reviewer
subagent flagged that this would force exactly that violation once M8 existed, so it was
refactored before committing — the module docstring and
`test_invalid_citations_rejects_a_clause_not_embedded_in_the_store` now pin down that a real
clause id the store never embedded is still rejected (the validator doesn't "helpfully" fall
back to the contract file).

Deterministic vs probabilistic: entirely deterministic. `evidence_complete` and
`contradiction_detected` are declared as plain booleans this milestone because the code
that computes them (M6 fraud, M7 consistency) doesn't exist yet; the test file derives them
from the raw dataset where it can (e.g. CLM-SYN-002's missing attachment) and says
explicitly, in a comment, exactly where it's a don't-care rather than a verified fact (see
CLM-SYN-004's `contradiction_detected`).

Jury question this invites: "Why does the citation validator take an EvidenceStore and
nothing else?" — Answer: so the same function the arbiter calls on its own output can never
be tempted to go back to a raw file to resolve a citation — "exists" means "exists in the
structured evidence the arbiter was actually blind-fed," which is the traceability
guarantee CLAUDE.md asks for, not just a schema check.

## M6 — Fraud aggregator

What was built: `backend/vericlaim/fraud.py`'s `assess(facts: FraudFacts) -> FraudInfo`, a
pure function with 4 named, weighted signals: estimate dated before the incident (0.4),
declared-vs-estimate amount mismatch over 20% relative difference (0.3), policy started
within 30 days of the incident (0.2), and vague-timing keywords ("alleged", "overnight") in
the description (0.3). Score is `min(sum(fired weights), 1.0)`; `REVIEW_THRESHOLD = 0.5`.
Matches `expected-results.json` exactly: SYN-001/002/004 → 0.0 (low), SYN-003 → 1.0 (high,
all 3 non-timing-unrelated signals fire) — see `backend/tests/test_fraud.py`.

The estimate-before-incident and amount-mismatch checks only fire when
`contract.retriever.is_collision_covered(incident_type, coverage)` is true. This matters
because the dataset reuses the literal same `repair-estimate.txt` (1850 EUR, dated
2026-11-18) across SYN-001, SYN-003 *and* SYN-004 — unconditionally comparing SYN-004's
declared 3100 EUR / 2026-11-28 against that shared file would flag it too, even though
SYN-004 is excluded from coverage on an entirely different clause (C-02, mechanical
failure) and that repair estimate is never relied on for any decision in that case.
`is_collision_covered` was refactored in this milestone to take plain `(incident_type,
coverage)` args instead of a `ContractSignals` object specifically so `fraud.py` could call
the *exact* function `contract/retriever.py`'s clause selection uses, rather than
approximating it with its own `incident_type == "collision"` check and risking the two
quietly drifting apart later (a gap the reviewer subagent found before this was committed —
the first version's gate didn't check `coverage` at all).

Deterministic vs probabilistic: entirely deterministic/rule-based, documented as such in
the module docstring. Every weight and threshold is a named module-level constant, not a
magic number, and none of them were tuned against a held-out set (M11's eval split doesn't
exist yet this session).

Jury question this invites: "Isn't gating two signals on `incident_type`/`coverage`
exactly the kind of overfitting CLAUDE.md warns against?" — Answer: no — the forbidden kind
is branching on *which claim it is* (a literal `claim_id` or filename check); this branches
on a property every claim has (whether its own declared type is one where the attached
repair estimate is actually used for anything), reuses the exact same test the clause
selector already uses for an unrelated reason, and the reviewer subagent specifically
grepped `backend/vericlaim/` for any `claim_id`/filename string and found none.

## M7 — Consistency auditor

What was built: `backend/vericlaim/consistency.py`'s `audit(store: EvidenceStore) ->
ConsistencyInfo`, reading only the EvidenceStore (no file IO — same discipline the blind
arbiter needs). Three cross-modal checks: declared incident_type vs policy coverage list;
repair-estimate date vs incident date; declared amount vs repair-estimate amount. The
date/amount checks are gated by the same `is_collision_covered()` fraud.py already uses
(imported, not re-derived) — for the identical reason: the dataset reuses one
repair-estimate.txt across SYN-001/003/004, and for a claim excluded on an unrelated clause
that shared, stale estimate isn't an inconsistency, it's irrelevant. Status: 0 issues →
`consistent`, 1 → `ambiguous`, 2+ → `inconsistent` (`INCONSISTENT_ISSUE_COUNT`, a documented
constant, not tuned to any one case). Matches PLAN.md's M7 "Done when" exactly: SYN-003 →
`inconsistent` with issues literally naming `ev-pdf-estimate-date`/`ev-form-incident-date`
and `ev-form-declared-amount`/`ev-pdf-estimate-amount`; SYN-001/002/004 → `consistent`.

Deterministic vs probabilistic: entirely deterministic — plain comparisons over values
already sitting in Evidence.attributes, no scoring model.

Jury question this invites: "SYN-004 shares the exact same mismatched repair estimate as
SYN-003 — why isn't it also flagged inconsistent?" — Answer: because that estimate is never
relied on for SYN-004's decision at all (it's excluded on C-02, mechanical failure,
independent of any repair amount); flagging a date/amount mismatch nobody is using would be
noise, not a finding — the same reasoning M6's fraud.py already documents for the identical
dataset quirk, reused here via the same `is_collision_covered()` call rather than a second,
possibly-divergent copy of the rule.

## M8 — Blind arbiter

What was built: `backend/vericlaim/arbiter.py`'s `decide(store: EvidenceStore) -> Decision`
— a single-argument, pure function (PLAN.md sketched `decide(store, policy_view)`; the
second argument turned out to be unnecessary, since every policy fact `form.py` extracts is
already embedded in the store as ordinary evidence — one input is strictly blinder than
two). Branches, in order: missing document evidence → `human_review` (C-03); type excluded
from coverage → `not_covered`/`automatic` (C-02); a detected contradiction *or* a fraud
score at/above `fraud.REVIEW_THRESHOLD` → `fraud_review` (C-01+C-04); otherwise →
`covered`/`automatic` with `eligible_amount_eur = estimate_amount - deductible` (C-01+C-05),
downgraded to `human_review` if consistency is merely "ambiguous" or confidence falls below
0.6. Image evidence showing actual damage is cited alongside the form/document facts when
relevant, so a decision doesn't rest on text evidence while an existing damage photo sits
unused. `contract/retriever.py`'s `Clause` import was moved behind `TYPE_CHECKING` so this
module's own runtime import graph has zero file I/O (checked by a static AST walk over
`arbiter.py`'s own import statements in `backend/tests/test_arbiter.py`, which also bans
the two project modules that do real file reads, `chunker`/`ingest`, by name — not just
stdlib modules).

Every citation `decide()` produces is checked before it's returned: level 1
(`invalid_citations`, M5) confirms the id exists in the store; level 2
(`citation_supports_value`, also M5) confirms the evidence cited for `eligible_amount_eur`
actually carries that value. A citation that fails either fails the whole decision closed —
`undetermined`/`human_review`/`ErrorState.CITATION_INVALID`, citations cleared — rather than
being dropped or silently fixed. No retry loop: `decide()` is a pure function of its input,
so calling it again on the same store can't produce a different answer — a citation
mismatch here means the orchestrator (M4) failed to embed something it should have, which
is a bug to fix upstream, not something regenerating helps with. The "regenerate ≤2" policy
in PLAN.md's M8 bullet is written for a probabilistic (LLM) arbiter, which this session
doesn't have (see PLAN.md Deferred).

Two real gaps the reviewer subagent found before this was committed: (1) the fraud score
was computed but never actually consulted for routing — a claim could score high purely on
vague-timing/recently-started-policy signals (which `consistency.py` has no cross-check
for) and still fall through to automatic approval; fixed by routing to `fraud_review` on
`contradiction_detected OR fraud_score >= REVIEW_THRESHOLD`. (2) `citations.py`'s own
docstring claimed the arbiter calls `citation_supports_value`, but nothing did — fixed by
wiring it into the final validation step (it's provably tautological today, since
`eligible_amount_eur` and the citation read the identical attribute; the wiring is drift
protection, tested by monkeypatching the function rather than by a naturally-divergent
store, since none exists).

Deterministic vs probabilistic: entirely deterministic — the arbiter's every branch is a
fixed rule over data already in the store; no LLM anywhere in this module.

Jury question this invites: "How do you actually know the arbiter never saw a raw file?" —
Answer: three independent checks, not just a promise: (1) a test asserts `arbiter.py`'s own
`import`/`from` statements contain no file/IO module, stdlib or project-internal
(`chunker`/`ingest`); (2) a test builds a `Decision` from a sample claim, deletes every raw
file behind it, and calls `decide()` again on the *same* store object, asserting an
identical result; (3) `decide()`'s only parameter type is `EvidenceStore`, so there's
nowhere for a path to even enter the function signature.

## M9 — Letter writer

What was built: `backend/vericlaim/letter.py`'s `draft_letter(decision: Decision) -> str` —
strictly blinder than the arbiter: it imports only `Decision`, not `EvidenceStore`, so a
letter can only ever say what the final Decision itself says. Four paragraph shapes
(covered, not_covered, fraud_review, human_review) plus an optional clause-citation
paragraph (`decision.citations`, filtered to non-`ev-` ids) and an optional fraud-signals
paragraph (`decision.fraud_signals`, verbatim — never re-derived).

**PLAN.md's M9 checkbox is deliberately left unticked** even though the function and its
tests are done: the milestone's own "Done when" is "letters for the 4 cases land in
`results/letters/`," which needs the orchestrator (M4, next) to actually run the 4 cases
and write files — ticking it now would overstate what this diff does, which is exactly the
kind of gap EVALUATOR_GUIDE.md's signals-of-concern section warns about hiding.

The reviewer subagent caught a real BLOCKER before this was committed: `_decision_paragraph`
branched only on `decision.decision == "covered"`, never on `needs_human_review` — but
`arbiter.py` can legitimately produce `decision="covered"` with `needs_human_review=True`
(ambiguous consistency, or confidence below 0.6). The letter was unconditionally promising
a final settlement amount in that case, directly contradicting the Decision's own
human-review flag. Fixed: a "covered" letter now adds an explicit "cette prise en charge
reste provisoire" sentence whenever `needs_human_review` is true. Also fixed the same pass:
`eligible_amount_eur` is a `float` (document parsing can produce `1850.0`), and the letter
was printing that raw value — a client-facing letter should never show a stray ".0".

Deterministic vs probabilistic: entirely deterministic string templating — no LLM rewrite
this session (PLAN.md marks that optional; deferred, see PLAN.md's Deferred section).

Jury question this invites: "How do you guarantee the letter never says something the
Decision doesn't actually support?" — Answer: `draft_letter` has no other source of
information — it cannot read evidence, the contract, or any raw file, only the 7 fields on
the `Decision` object it's handed, and it never asserts a number or a clause id that didn't
come from one of those fields verbatim.

## M4 — Orchestrator

What was built: `backend/vericlaim/orchestrator.py`'s `run_claim_async(claim_ref)` — a
static graph: validate → specialists (parallel, via `asyncio.gather`/`asyncio.to_thread`)
→ fraud ∥ consistency (parallel) → clause lookup → blind arbiter → letter, plus
`backend/vericlaim/cli.py` (`make run CLAIM=...`) and `write_trace`/`write_letter`, which
produce `runs/<claim_id>/trace.json` and `results/letters/<claim_id>.txt` for real.

Deliberate deviation from ARCHITECTURE.md's diagram: it shows "contract reasoner" running
in parallel with "fraud aggregator", both before "consistency auditor". Here, clause
selection needs to know whether a contradiction was *detected* — consistency's own output —
to decide whether C-04 applies, so clause lookup runs after consistency, not parallel with
fraud. Fraud and consistency don't depend on each other and do run in parallel, which is
the actual parallel-orchestration claim this session makes (agents are synchronous
CPU-bound Python this session — no LLM/network calls yet — so `asyncio.to_thread` buys real
OS-thread concurrency, not just the pattern, but there's nothing slow enough yet for it to
matter at these latencies).

Running this for real (not just reasoning about it) surfaced three bugs across already-
committed modules, each found by actually executing the pipeline end to end rather than by
re-reading the code:

1. **The demo claim (`CLM-DEMO-001`) came back `not_covered`.** Its inline policy writes
   coverage as a French label (`"dommages collision"`); the synthetic dataset uses the
   English slug (`"collision_damage"`); `is_collision_covered()` only matched the slug. A
   first fix normalized the label at ingestion, which the reviewer subagent caught leaking
   `"collision_damage"` into a French evidence sentence in `form.py` — moved instead to
   `contract/retriever.py`'s one comparison site (`_COLLISION_DAMAGE_LABELS`), so
   `Policy.coverage` stays the policy's own original label for display, and only the
   comparison recognizes both vocabularies.
2. **The same demo claim then came back `ambiguous`/`human_review`.**
   `consistency.py`'s type-vs-coverage check had its *own* hardcoded `"collision_damage"
   not in coverage` test, independent of fix #1 — fixed by making it call
   `is_collision_covered()` too, so there's exactly one place that vocabulary lives.
3. **A fraud-score-only "high risk" case (no cross-evidence contradiction, just e.g. vague
   timing wording) reached `citation_invalid` instead of `fraud_review`.** `arbiter.py`
   computed `contradiction_detected` as `consistency.status == "inconsistent" OR fraud.score
   >= REVIEW_THRESHOLD`; `orchestrator.py`'s clause-lookup step computed it as only the
   first half, so it never embedded C-04 for that case, and the arbiter then correctly (but
   uselessly) rejected its own citation of a clause nobody had embedded. None of the 4
   required cases exercise this path — CLM-SYN-003 already has `status == "inconsistent"` —
   so the dev-set tests passed while this stayed broken; caught by the reviewer subagent,
   not by the 4-case check. Fixed by extracting `fraud.is_high_risk(score, status)` as the
   one shared predicate both call sites use.

All three are the same shape: the same fact got computed twice, in two modules, and quietly
drifted. The fix pattern each time was the same too — delete one of the two computations
and import the other, rather than trying to keep both in sync by hand.

Deterministic vs probabilistic: entirely deterministic — the graph's structure is fixed
code; `_run_traced` catches exceptions but makes no decisions.

Jury question this invites: "What actually happens if an agent crashes mid-run?" — Answer:
demonstrated, not asserted — `test_killing_the_document_agent_still_yields_a_decision_
routed_to_human_review` monkeypatches `document.run` to raise, runs the full graph on a
normally-`covered`/`automatic` case, and asserts the result is `human_review` with the
trace naming the exact failed step and exception message, not a crash.

## M10 — The 4 cases end-to-end

What was built: no new business logic — M0-M9 already produced the right decision for
every required case (verified by re-running `make run` on all 4 and diffing by hand against
CLAUDE.md's table; `test_run_claim_matches_expected_results_end_to_end`, added back in M4,
already covered this parametrically). M10's own work is regression-proofing that result:

1. `results/example-decision.json` — the literal output of `python -m vericlaim.cli
   CLM-SYN-001`, in the field shape RESULTS_EXPECTATIONS.md specifies.
2. `test_example_decision_file_matches_a_live_run_of_syn_001` (`backend/tests/
   test_orchestrator.py`) — loads that file, validates it as a `Decision`, and asserts it
   equals a *fresh* `run_claim("CLM-SYN-001").decision`. Without this, the committed JSON
   could drift silently the next time arbiter.py or fraud.py changes; with it, drift is a
   failing test, not a stale example nobody notices.
3. Three end-to-end perturbation tests, run through the real `run_claim` graph (not a
   hand-built `EvidenceStore`, which M5/M8's unit tests already cover at the module level):
   - **removed attachment** — strip CLM-SYN-001's repair-estimate attachment; must reach
     the same shape as CLM-SYN-002 (`C-03`, `human_review`, zero fraud signals — CLAUDE.md
     rule 5: missing evidence is explicitly not a fraud signal).
   - **shifted date** — move CLM-SYN-001's incident date to *after* its repair estimate's
     date (normally the estimate follows the incident). This fires fraud.py's
     estimate-before-incident signal (score 0.4, under `REVIEW_THRESHOLD`) *and*
     consistency.py's own date check (status "ambiguous") independently — the coverage
     decision itself doesn't flip (0.4 < 0.5, status isn't "inconsistent"), but the
     ambiguous consistency alone routes it to `human_review` instead of `automatic`. A risk
     signal changing the route without ever being treated as proof.
   - **invented citation** — monkeypatch `arbiter.select_clauses` (arbiter's own imported
     name, not orchestrator's separate one) to append a fake `"C-99"`, so the arbiter cites
     a clause the orchestrator's clause-lookup step never embedded as evidence. Run through
     `run_claim`, not `decide()` directly, to prove the citation validator fails closed at
     the actual entry point: `error_states == [citation_invalid]`, `citations == []`,
     `human_review` — rejected explicitly, not silently dropped (CLAUDE.md rules 2 and 3).

Deterministic vs probabilistic: entirely deterministic; this milestone adds tests and a
fixture file, no new runtime logic.

Jury question this invites: "Your fraud score and your consistency check both looked at the
same two dates — isn't that redundant?" — Answer: no, they answer different questions on
purpose. `fraud.py`'s signal says "this specific pattern (estimate predates incident) is
individually worth 0.4 points of suspicion, named and explained." `consistency.py`'s check
says "these two pieces of evidence don't agree with each other, independent of any fraud
weighting." The shifted-date perturbation test is the proof that they're wired separately
yet reach a coherent outcome together: a single date shift produces one fraud signal *and*
one consistency issue, and it's the consistency side — not the fraud score — that ends up
flipping the route here, which is itself worth being able to show.

## M11 — Mini eval bench

What was built: `eval/perturb.py` (the 3 PLAN.md perturbations — removed attachment,
shifted date, invented citation — as a reusable `Perturbation` list, each running
`CLM-SYN-001` through the real `run_claim` graph with one module-level function swapped and
restored in `finally`, no pytest fixture available outside tests) and `eval/run_eval.py`
(`make eval` -> `python -m eval.run_eval`): runs the 4 synthetic cases + the 3 perturbations,
writes `results/metrics.json` and `results/report.md`. `backend/tests/conftest.py` adds the
repo root to `sys.path` so `backend/tests/test_eval.py` can import the `eval` package, which
lives outside `backend/` (the only directory `pyproject.toml` installs).

Metrics reported: decision accuracy, route accuracy, a fraud-risk bucket (low/unknown/high,
derived from `Decision.fraud_score` vs `REVIEW_THRESHOLD` and whether `C-03` was cited — a
reporting-only label, not a new schema field) checked against `expected-results.json`'s own
`fraud_risk` column, a full confusion matrix for that bucket (currently a perfect diagonal),
invalid-citation rate (0%), and mean per-claim latency. Precision/recall/F1 for fraud are
deliberately *not* computed: at 4 labeled cases and 3 buckets, a per-class ratio of tiny
integers would look more rigorous than it is — the confusion matrix is the honest version of
the same information at this sample size, and `results/report.md` says so explicitly rather
than implying a metric that wasn't actually measured.

**Dev set only**, stated as the first line of `results/report.md`, not just in `PLAN.md`:
`data/synthetic-dataset`'s 4 cases are both the demo data and the only test data this
session. No rule, threshold or weight anywhere in this codebase was tuned against a
different, unseen set. A separate held-out split was never attempted this session — named
explicitly as a known limit in the report rather than silently absent.

Deterministic vs probabilistic: entirely deterministic — the eval bench adds no runtime
decision logic, only aggregation and reporting over the real pipeline's own outputs.

Jury question this invites: "Why trust a 100% accuracy number from only 4 cases?" — Answer:
we don't present it as generalization — `results/report.md`'s first paragraph says these are
the only labeled cases this session has, used throughout development, not a held-out set;
the number means "the rules we wrote reproduce the table we wrote them against," which is a
much weaker (and honestly stated) claim than "this generalizes."

## M16 — Docs + demo

What was built: `README.md` gained a "Notre prototype" section with the actual commands
(`make install/test/lint/run/eval`) — the previous README was still the unmodified
hackathon starter kit, mentioning none of them (`make install`, `make test`, `backend/
vericlaim` appeared nowhere in it). `docs/limits.md` (what's not built and why, cost,
latency, risks, prioritized next steps) and `docs/demo-script.md` (a timed walkthrough:
normal case CLM-SYN-001 → suspicious case CLM-SYN-003 → degraded case CLM-SYN-002 → blind-
arbiter/citation-validator proof → `make eval`, with an anticipated-questions table pointing
at the exact file to open for each). `SUBMISSION.md`'s checklist is now ticked to match
reality: 9 of 10 items, with the one left unticked ("presentation de 5 a 8 minutes") because
a script existing is not the same claim as having actually presented — ticking it would be
exactly the kind of overclaiming EVALUATOR_GUIDE.md's red-flag section warns about. Grepped
all tracked files for secret-shaped key/token/password strings and email addresses before
this commit: none found; `.env` stays untracked (only `.env.example`, all values empty).

Deterministic vs probabilistic: entirely deterministic — this milestone is documentation
only, no runtime logic changed.

Jury question this invites: "Your own checklist still has an unticked box — why?" — Answer:
because it's true. The demo script is ready and has been rehearsed against the real CLI
output in this document, but "presentation de 5 a 8 minutes" describes the live defense
itself, which hasn't happened yet — ticking a box for something that hasn't occurred would
be a smaller version of the exact failure mode (claiming more rigor than was done) this
whole project's rules exist to prevent.

## Bugfix (post-M16) — a degraded specialist was silently indistinguishable from a clean one

A jury-style review (via the `jury` subagent) fed a corrupted SVG through the real
`run_claim` pipeline — not one of this repo's own tests — and found that `agents/image.py`'s
`run()` correctly returns `AgentResult(error=ErrorState.LOW_QUALITY, detail=...)` for an
unreadable file, but `orchestrator.py`'s `_run_specialists` only marked a trace step
`"error"` when the agent *raised*. A normal return with `error` set and no evidence was
recorded as `status="ok"`, and the claim resolved exactly as if the photo had never been
attached — a direct breach of CLAUDE.md rule 3 ("invalid outputs ... stay observable ...
never silently fixed").

Fix: `_run_specialists` now returns a third value, `agent_errors: list[ErrorState]`; when
`AgentResult.error` is set, the step's `StepTrace` is rewritten to `status="error"` with a
detail string (independently of whether that `AgentResult` also carries partial evidence,
e.g. `document.py`'s missing-critical-field branch — both the partial evidence and the
error marking happen, neither drops the other, since they're two separate `if` checks, not
`if/elif`). A new helper, `_with_extra_error_states`, merges these into the final
`Decision.error_states` (additive, deduplicated, order-preserving — never drops an error the
arbiter already set, e.g. `citation_invalid`).

Deliberately *not* changed: the coverage/route decision itself when only the image modality
degrades. Image evidence is supplementary, not load-bearing for coverage/amount the way the
repair estimate already is (handled correctly via `evidence_complete`) — fixing the
observability gap doesn't require redesigning routing. `arbiter.py` has no diff; blind-
arbiter discipline is untouched.

Checked for the same gap elsewhere and found none: `form.py::run` never sets `.error` at
all; `fraud.assess`/`consistency.audit` return plain dataclasses with no `.error` field to
drop (a raise there is already caught by `_run_traced`); `_run_clause_lookup`'s `build()`
likewise has no `.error` field, and a missing clause it fails to embed is already caught
independently by the arbiter's own citation validator (pre-existing M8 design).

Deterministic vs probabilistic: entirely deterministic — a trace/error-propagation fix, no
new decision logic.

Jury question this invites: "If an agent fails silently somewhere, how would I know?" —
Answer: demonstrated, not promised — `test_corrupted_image_attachment_is_not_silently_
dropped` reproduces the exact scenario the jury review found, and asserts both the trace
step's status and `Decision.error_states` surface it, not just `runs/<claim_id>/trace.json`
in isolation.

## M13 — Static review portal + eval dashboard

What was built: `eval/portal.py` (`make portal` -> `results/portal.html`), a new milestone
added to PLAN.md this session to close BRIEF.md's Advanced-level requirement for a "portail
de revue et tableau de bord d'evaluation" (CLAUDE.md: "a human review portal and an
evaluation dashboard") — the one piece of the Advanced-level target architecture still
missing after M0-M11/M16. No Next.js: PLAN.md's own 2-hour strategy had already named the
fallback this builds ("a single static HTML page rendering results/report.md is a cheaper
substitute than a full app") — one self-contained HTML file, no JS framework, no network
asset, no server.

The page has two parts: an eval-dashboard section built from `results/metrics.json` (as
written by `make eval` — read from disk, not recomputed, so `make portal` doesn't also
churn metrics.json's latency numbers on every run), and one review card per synthetic case,
built by actually running `run_claim()` fresh for each (metrics.json alone doesn't carry
evidence text, trace detail or letter text). Every citation — both evidence ids and clause
ids like `C-01` — is resolved to its real text via `_citation_text()` (clause ids go through
`contract.retriever.clause_evidence_id()`, the exact same id the orchestrator's clause-
lookup step and the arbiter's own citations already use, verified against the real store
rather than assumed), so a reviewer never has to look an id up elsewhere. A degraded agent
step (reusing the LOW_QUALITY bugfix's exact scenario) renders with a visibly flagged trace
row and an error badge — confirmed by a dedicated test, and confirmed that the 4 real cases
render zero such rows (`grep -c 'class="trace-error"'` on the generated file is 0). All
dynamic text goes through `html.escape()` before interpolation.

Deliberately not built: this reads already-computed `Decision`/`EvidenceStore` objects via
`run_claim()` and constructs none itself — `arbiter.py` has an empty diff, no decision or
citation-validation logic changed. `results/portal.html` is committed alongside this entry,
consistent with `results/metrics.json`/`results/report.md` already being tracked generated
artifacts since M11.

Deterministic vs probabilistic: entirely deterministic — HTML templating over the real
pipeline's own outputs, no new decision logic.

Jury question this invites: "Why a static HTML file instead of the Next.js portal CLAUDE.md
describes?" — Answer: the grading anchors (EVALUATOR_GUIDE.md's "code to examine" list and
the Advanced-level architecture description) ask for a portal and a dashboard to exist and
be inspectable, not for a specific framework; a server adds a failure mode and a dependency
for zero additional traceability over a static file a reviewer opens directly, for the scope
of this session (see `docs/limits.md`'s "prochaines etapes" for a real Next.js app as a
later, not-yet-needed step).

## M15 — Short PDF report

What was built: `docs/build_report.py` (`make report`) -> `docs/VeriClaim_Rapport.pdf`,
closing the one BRIEF.md "Livrables attendus" item (#5: "une courte presentation de
l'approche, de l'architecture et des resultats") that had no standalone file yet --
`docs/demo-script.md` is a live-demo walkthrough, not a shareable report. Uses `reportlab`
(`pip install reportlab`), a one-off documentation-generation dependency deliberately kept
out of `pyproject.toml`: it is not a `vericlaim` runtime dependency, is not needed by
`make install`/`make test`, and the script itself is not covered by `make lint` through the
Makefile's `ruff check backend eval` (ruff was still run on it manually while writing it, via
the project's `PreToolUse`/`PostToolUse` hooks, which check every file on every edit
regardless of what `make lint` itself scopes to).

Content pulls live numbers from `results/metrics.json` (the 4-case table, decision/route/
fraud-bucket accuracy, the confusion matrix, the 3 perturbations) rather than hardcoding
them, so the report cannot silently drift from what the pipeline actually produces the next
time something changes upstream -- the same discipline `eval/portal.py` (M13) already
established. 2 pages after trimming spacing to avoid a near-empty trailing page: 1)
presentation generale, 2) architecture (the static graph, EvidenceStore, blind arbiter,
citation validator, the 5 named error states, the portal), 3) deterministic-vs-probabilistic
choices and why, 4) the 4-case results table, 5) eval metrics (with the dev-set-only
disclosure as the very first sentence of that section, not buried), 6) known limits and
next steps. One early bug caught by actually rendering the PDF to images and reading them,
not just trusting the script ran without error: a Unicode "∥" (parallel) character in the
pipeline-diagram text rendered as a solid glyph box in reportlab's default font -- replaced
with plain "/" rather than relying on an exotic character the built-in font doesn't cover.

Deterministic vs probabilistic: entirely deterministic -- PDF templating over already-
computed metrics, no new decision logic.

Jury question this invites: "How do we know these numbers in the PDF match what the code
actually does?" -- Answer: they're read from `results/metrics.json` at generation time, the
same file `make eval` writes from a real run of the pipeline and that
`backend/tests/test_orchestrator.py::test_example_decision_file_matches_a_live_run_of_syn_001`
and the eval test suite already check for drift -- the PDF has no separate source of truth
to fall out of sync with.

## M14 — Next.js frontend

What was built: `frontend/` -- Next.js (App Router), TypeScript, Tailwind CSS v4, the exact
stack BRIEF.md's tech section names. Added after M13, not instead of it: M13's static
`results/portal.html` already closed the Advanced-level grading requirement, so this is an
enhancement built once the team chose to spend more time, not a gap being filled.

Static export (`next.config.ts`: `output: "export"`) -- no server, no API, no network call
at runtime, consistent with the rest of the project. Data comes from
`eval/export_frontend_data.py` (`frontend/src/data/cases.json` + `metrics.json`), wired as
`predev`/`prebuild` in `frontend/package.json` so `npm run dev`/`npm run build` always
regenerate fresh case data from the real pipeline first -- falling back to whatever's
already committed (with a warning, not a failure) if Python/vericlaim isn't set up, so the
frontend still builds for someone who only has Node. Citation resolution
(`_citation_text()`/`clause_evidence_id()`) is the exact same logic `eval/portal.py` already
uses, not a second hand-written copy that could silently diverge from what a clause
citation actually resolves to.

Two routes: `/` (eval dashboard -- accuracy, confusion matrix, perturbations, with the
dev-set-only disclosure as the first thing on the page) and `/claims` + `/claims/[id]`
(review portal -- per-claim decision, fraud signals, every citation resolved to its real
evidence/clause text, the execution trace with an "error" row visibly styled, not hidden,
and the generated letter). `generateStaticParams()` on `/claims/[id]` statically exports all
4 real claim pages at build time, verified: `make web-build` produces
`/claims/CLM-SYN-00{1..4}.html` for real, `npm run lint` is clean, and the pages were opened
and visually checked in the browser (dashboard numbers, route badges, resolved citation
text, and the `fraud_review` case's trace table all render correctly).

Deterministic vs probabilistic: entirely deterministic -- a presentation layer over the real
pipeline's own outputs (via the JSON export), no new decision logic. The only thing that
could "diverge" is the JSON export's own shape drifting from what the Python side actually
produces, which the committed `backend/tests/test_export_frontend_data.py` checks against a
live `run_claim()` call, not a fixture.

Jury question this invites: "Does the frontend call an LLM or make any network request?" --
Answer: no -- `next.config.ts` forces a static export, the two pages read local JSON bundled
at build time, and there is no `fetch()` to anything in the app. The entire frontend can be
inspected and rebuilt with zero network access once `npm install` has completed once.

## M17 — LLM enhancement layer

What was built, once a real `GEMINI_API_KEY` became available and the team chose to go
past the 2-hour deterministic-only scope: `backend/vericlaim/llm_client.py`, one shared
LiteLLM client every optional role goes through -- per-role model from
`config/models.yaml` (`LLM_MODEL_<ROLE>` env override for local experimentation),
throttling, and retry-with-backoff on 429 **and** on `ServiceUnavailableError`/
`InternalServerError`/`APIConnectionError`. The 503 case is not theoretical: a live test
against this exact key hit "This model is currently experiencing high demand... try again
later" mid-session, and the original 429-only retry treated it as a hard failure,
aborting that model's entire benchmark run in `eval/model_bench.py` too (same gap existed
in both places independently -- fixed in both, same way). An on-disk response cache under
`runs/.llm_cache/` (that directory is already gitignored via `runs/`) means a repeated
`make test-llm`/eval run on an unchanged prompt costs no quota.

Three roles, matching CLAUDE.md's Stack section (arbiter, vision, letter) and the fiche de
projet's own agent table -- each optional, each with its own deterministic fallback, none
ever the default:

- **vision** (`agents/image.py`): a raster (.jpg/.png) attachment, previously always
  `extraction_failed` ("raster image analysis not implemented this session"), now tries a
  VLM call first when a key is configured. The result is validated against the *exact same
  closed zone/severity vocabulary* the deterministic SVG path already uses
  (`_ZONE_KEYWORDS`, `{"none","moderate"}`) before being accepted -- an invented zone name
  is rejected, falling back to `extraction_failed` exactly as before. Confidence is
  deliberately lower (0.7) than the tuned deterministic values, since a VLM read is less
  certain than a keyword/color match built for these exact demo SVGs.
- **letter** (`letter.py`): `draft_letter_enhanced` is what the orchestrator now calls
  instead of `draft_letter` directly -- it tries an LLM rewrite, self-checks it with
  `letter_passes_rules` (mentions the decision, the eligible amount if any, every cited
  clause id, and never a fraud-proof phrase like "fraude detectee"), and falls back to the
  original deterministic `draft_letter` if the call fails or the output fails any check.
  `draft_letter` itself is completely untouched -- every pre-existing letter test still
  passes unmodified, and `draft_letter_enhanced` is bit-for-bit `draft_letter(decision)`
  whenever no key is configured, proven by test
  (`test_enhanced_letter_matches_the_deterministic_one_without_a_key`).
- **arbiter** (new module, `arbiter_llm.py`, not a change to `arbiter.py`): the design the
  fiche de projet actually describes ("Modele de langage a sortie structuree et citations
  imposees"). Same blindness contract as the deterministic arbiter -- `decide_with_llm`'s
  only parameter is an `EvidenceStore`, checked by the identical AST-level "no file/IO
  import" test. Citations go through the exact same `contract.citations.invalid_citations`
  validator, with CLAUDE.md rule 2's regenerate-on-citation_invalid, max 2 retries, then
  `needs_human_review`/`citation_invalid` -- the deterministic arbiter never needed that
  retry loop (it's a pure function), so this is the path rule 2 was actually written for.
  `orchestrator.py`'s new `_decide()` is the coordinator deciding, in code, which arbiter
  runs (CLAUDE.md rule 4): the deterministic one always, unless `VERICLAIM_ARBITER=llm` is
  explicitly set, and even then falling back to the deterministic one on any failure. This
  env var is never set by `make test`/`make eval`/plain `make run`.

`eval/model_bench.py` (`/pick-model`, `make model-bench`): lists every
`generateContent`-capable model this key can reach via the Generative Language API,
excludes non-chat modalities by name (image/music generation, transcription, the
IDE-agent-named products this environment's catalog happens to include), and benchmarks
each on the 3 role tasks against the dev set's own data -- never a stability pre-filter
(the ListModels API's own `description` field says "Stable" for `gemini-2.5-flash`, which
then 404s as "no longer available to new users" on an actual call; stability metadata
here doesn't reliably predict live availability for a given key, so "prefer stable" is
applied only as a *tie-breaker* when picking among models that actually worked, not as a
pre-filter that could silently exclude the one that does).

Deterministic vs probabilistic: the enhancement layer is, by definition, probabilistic --
that is the entire point of building it. What stays deterministic and unconditional: every
validator (citation existence, letter rules, zone/severity vocabulary), every fallback
path, and the coordinator's own choice of which arbiter to call.

Jury question this invites: "If a key is configured, does the system ever behave
unpredictably?" -- Answer: only inside the three optional roles, and even there, every
output is validated against the same deterministic rules a human-written one would have
to satisfy -- an LLM output that fails validation never reaches the final `Decision`
or letter; it is discarded in favor of the deterministic path, the same "reject
explicitly, never silently fix" discipline CLAUDE.md rule 3 already requires everywhere
else in this codebase.

## M18 — Demo video

What was built: a ~94-second French demo video (`demo/vericlaim-demo.mp4`, 18.5 MB, well
under the 50 MB limit) following `docs/demo-script.md`'s own structure, "Google product
demo" style, built in three stages:

1. `demo/record.py` (Playwright, Python): serves `frontend/out/` (the same static export
   M14 already produces) on localhost and records 4 scenes -- normal (CLM-SYN-001),
   suspicious (CLM-SYN-003), degraded (CLM-SYN-002), dashboard -- each under 20s. A
   DOM-injected cursor (a styled `<div>`, CSS-transitioned, moved in lockstep with real
   `page.mouse.move()` calls) stands in for the OS pointer, which Chromium's own video
   capture never renders. Each highlighted component gets a real click ripple, a
   4-rectangle "spotlight" dim (keeps the highlighted element's own stacking context
   untouched, rather than z-index tricks), a yellow outline, and a French callout bubble,
   held 2.6-3s. Every highlight's bounding box and scene-relative timestamp is logged to
   `demo/steps.json`. One real bug found and fixed by actually running this against the
   frontend rather than trusting the markup: `Card` (`frontend/src/components/Card.tsx`)
   destructured only `{children, className}`, silently dropping any other prop --
   `data-demo="..."` attributes added to `<Card>` for Playwright targeting never reached
   the DOM. TypeScript raised no error either. Fixed by spreading `...rest` onto the
   underlying `<section>`.
2. `demo/generate_narration.py` (edge-tts, `fr-FR-YvetteNeural`): one narration track per
   scene (title, architecture, the 4 recordings, results) plus word-level captions built
   from edge-tts's own `WordBoundary` events -- real timestamps from the actual synthesized
   audio, never estimated from word count. A second real bug, also found by actually
   rendering a frame and looking at it, not by reasoning about the code: `@remotion/captions`'
   `createTikTokStyleCaptions` groups words into a page by the *gap* between them
   (`combineTokensWithinMilliseconds`), and fluent TTS speech has near-zero inter-word
   gaps -- the first render showed the *entire* narration as one giant caption block.
   Fixed by having the Python side mark an explicit `pageBreakAfter: true` every 5 words
   (the `Caption` type's own supported field for exactly this) and setting the gap
   threshold absurdly high in the Remotion component, so only the explicit markers ever
   fire a page break.
3. `demo/video/` (Remotion, scaffolded via this environment's `remotion-create` skill
   rather than hand-rolled): `TitleScene`, `ArchitectureScene` (an animated pipeline
   diagram -- the same validate/specialists/fraud+consistency/clauses/arbiter/letter chain
   `orchestrator.py` actually runs, not a generic illustration), `RecordingScene` (reusable
   across the 4 recorded scenes; reads `demo/steps.json` to zoom/pan into each highlight's
   bbox during its narration window and zoom back out, via `interpolate()` over
   hand-built keyframe arrays, not a canned transition), and `ResultsScene` (reads
   `results/metrics.json` directly, so the numbers on screen can't drift from the real
   eval bench). Stitched with `<Series>`. Scene durations are sized from the *actual*
   measured recording/narration lengths (`ffprobe`), not assumed.

Deterministic vs probabilistic: entirely deterministic once the recordings/narration exist
-- Remotion renders the same output from the same inputs every time. The recordings
themselves capture the real, deterministic pipeline's real output (same 4 synthetic cases,
unchanged); the narration audio is the one genuinely generative step (TTS), and it reads
from hand-written French text this team wrote, not anything model-generated.

Jury question this invites: "Is anything in this video staged or fake?" -- Answer: no --
every screen recording is Playwright actually driving the real Next.js static export
against the real pipeline's real output for the real 4 synthetic cases; the only
"production" layer is the narration voice, the cursor/highlight overlay, and the Remotion
composition around genuine screen captures.

## M19 — Local models only (Gemini/LiteLLM removed)

Built: the optional LLM layer (arbiter, vision, letter) now runs only on local models
served by Ollama. `llm_client.py` is ~180 lines of stdlib HTTP to `VERICLAIM_OLLAMA_URL`
(default `http://127.0.0.1:11434`, OpenAI-compatible `/v1/chat/completions`, so the vision
role's `image_url` messages are unchanged); any non-loopback URL is refused before a request
is made. No API key exists anywhere, `.env` is no longer read, `litellm` and `python-dotenv`
are gone. Why: the project sheet's "Cles d'API et services" section names the LLM provider
as "model local", and local inference keeps every claim on the machine (no free-tier data
sharing, no rate limits). Free-tier throttling/429 backoff were deleted rather than kept:
they solved a cloud problem we no longer have. `config/models.yaml` defaults
(`qwen2.5:3b` text, `qwen2.5vl:3b` vision) are sized for a 16 GB CPU-only laptop; they
were then benchmarked locally (M19b below).

Deterministic vs probabilistic: unchanged boundary. The default path is fully
deterministic; a local model only runs when `VERICLAIM_<ROLE>=llm` is set, with temperature
0 and a fixed seed, and every model output still goes through the same validators
(citation check with 2 regenerations, closed vision vocabulary, `letter_passes_rules`).

Jury question this invites: "Can a misconfiguration send claim data to a cloud model?" --
Answer: no. `llm_client.server_url()` rejects any URL whose host is not loopback
(`localhost`, `127.0.0.1`, `::1`) and raises `LLMUnavailable`, which every caller turns into
its deterministic fallback; `test_llm_client.py` asserts no request is even attempted for a
remote URL.

## M19b — Local model benchmark (`/pick-model`)

`make model-bench` on the 5 locally pulled models (CPU only, 16 GB RAM), 4 synthetic dev
cases, temperature 0 + fixed seed. The benchmark now records each model's license (read
from Ollama's `/api/show`) and only Apache-2.0 / MIT models are eligible. Full per-case
detail in `results/model-benchmark.json`; license texts in `models/licenses/`.

| model | license | arbiter | vision | letter | invented citations |
| --- | --- | --- | --- | --- | --- |
| qwen2.5:7b (4.7 GB) | Apache-2.0 | **75.0** (001, 002, 004) | - | 50.0 | 0 |
| phi4-mini (2.5 GB) | MIT | 25.0 (001) | - | **100.0** | 0 |
| qwen2.5vl:3b (3.2 GB) | Apache-2.0 | 25.0 (001) | **33.3** (left side) | 50.0 | 0 |
| qwen2.5:1.5b (1.0 GB) | Apache-2.0 | 0.0 | - | 50.0 | 0 |
| qwen2.5:3b (1.9 GB) | Qwen Research, non-commercial | 50.0 | - | 100.0 | 0 |

Choice: arbiter `qwen2.5:7b`, fallback `phi4-mini` (tie at 25 with qwen2.5vl:3b, smaller
model wins); vision `qwen2.5vl:3b`, no fallback; letter `phi4-mini`, fallback
`qwen2.5:1.5b` (three-way tie at 50, smallest wins). Latency is not a criterion.

Why qwen2.5:3b is out: a first pass picked it for arbiter and letter, then
`ollama show --license` showed the Qwen Research License (non-commercial use only). An
insurance triage tool is a commercial use case, so it is excluded even though it scored
well; every other Qwen 2.5 size we use is Apache-2.0.

Two measurement lessons. (1) This Ollama build enables Vulkan by default and picked the
`llvmpipe` software rasteriser as a "GPU": ~3 prompt tokens/s instead of ~175 on the plain
CPU backend. `make llm-serve` sets `OLLAMA_VULKAN=0`. (2) Scores are reproducible on one
backend, not across backends: qwen2.5:3b's letter score moved from 50 to 100 between the
Vulkan and CPU runs. Fixed seed + temperature 0 is not bit-exact across numeric backends.

What the failures show: every model misses CLM-SYN-003 (`not_covered` instead of
`undetermined` for a claim with contradictions) and only the 7B model sends the
missing-quote claim (SYN-002) to a human instead of deciding it. All citations were
valid, so the citation validator alone would not catch these. The vision model invented a
zone once ("pierre avant gauche", rejected by the closed vocabulary) and once gave an
in-vocabulary but wrong zone for the rear view.

Deterministic vs probabilistic: this benchmark is the evidence for keeping the
deterministic arbiter, letter template and SVG image path as the default; local models stay
an opt-in layer behind the same validators.

Jury question this invites: "Why not let the local LLM decide?" -- Answer: the best
permissively licensed local model gets 3 of 4 cases right and decides the contradiction
case instead of leaving it undetermined. The deterministic arbiter gets all 4 right with 0
invented citations, so the model is opt-in and every output still goes through the
validators.

## M20 — Judge-friendly portal (frontend redesign)

What was built: the Next.js frontend is rewritten for a reader with no technical
background. The home page tells the four demo claims as short stories (one sentence on what
to notice in each) with the outcome as a verdict stamp. Each claim page follows the real
order of processing: what the policyholder sent (form, drawings, quote, shown as-is), what
the system noted, the decision with its reasons, and the draft letter. Every reason has a
"Voir la preuve" link that jumps to the note it cites and highlights it (plain `:target`
CSS, no JavaScript). A new `/confiance` page lays out expected vs obtained results, the
three trap tests, the five guarantees and the honest limits in plain French; the execution
trace is kept behind a "Détails techniques" disclosure. Internal codes (`fraud_review`,
`C-04`...) never reach the screen untranslated: `frontend/src/lib/labels.ts` holds every
wording, and fraud is only ever "points à vérifier", never "fraude détectée" (rule 5).

Deterministic vs probabilistic: entirely deterministic. The pages render the pipeline's
own output (`eval/export_frontend_data.py`, which now also exports each claim's submitted
form fields and copies the synthetic attachments to `frontend/public/pieces/`); the
per-claim stories are fixed copy keyed by claim id, with a fallback to the claim's own
description for any other claim.

Jury question: "Are the stories on the home page written by an LLM, and could they
disagree with the actual decision?" Answer: no LLM is involved; they are four fixed
sentences written by the team. The stamp, amount, route and risk level next to each story
come from the pipeline's exported output, so a change in behaviour shows up on the page
even if the story text is stale, and `/confiance` compares every result to the expected
one from the subject.

## M21 — New claims from the site or the data folder, and the full pipeline page

What was built: claims are no longer limited to the 4 dev cases. Any folder in
`data/inbox/<ID>/` (claim.json + attachments, inline policy or a `policy_id` into the
synthetic policies) is resolved by the orchestrator like any other claim, so
`make run CLAIM=<ID>` works and the export puts it on the site. `backend/vericlaim/api.py`
(`make api`) is a local HTTP API: the portal's "Déposer un dossier" page posts the
declaration and files, the API writes them to `data/inbox/`, runs the same `run_claim`
graph and returns the result, which `/dossier?id=...` displays with the same component as
the exported claims (`ClaimView`). `/fonctionnement` walks through all 11 stages, from the
three ways a claim arrives to the outputs, with each stage's error exit and code file.

Deterministic vs probabilistic: entirely deterministic. The API only checks the request's
shape (types, sizes, extensions, safe file names) and refuses bad requests with a French
message; whether the claim makes sense is left to the pipeline, so an unknown policy comes
back as a routed decision with `invalid_input` (rule 3), not as an HTTP error. Standard
library instead of FastAPI: nothing to install, same choice as `llm_client.py`; bound to
127.0.0.1 with CORS for loopback origins only, uploaded files served with a sandboxing CSP.

Jury question: "A judge uploads a claim with personal data: where does it go?" Answer:
nowhere but this machine. It is written to `data/inbox/`, which git ignores (as is its
copy for the site, `frontend/src/data/inbox-cases.json`), the API listens on loopback only,
and the form says to use fictional data only. Submitted claims are also kept out of the
evaluation metrics, which only use the labelled dev set.

## M22 — Every picture goes to the local vision model by default

What was built: the vision role is now on by default (team decision). Every picture, SVG
drawings included, is sent to the local vision model (`qwen2.5vl:3b`) when a local server
answers; SVGs are rendered to PNG by headless Chromium, loaded as an `<img>` data URI so an
uploaded SVG cannot run script. The model's answer is accepted only inside the closed
vocabulary (3 zones, none/moderate). If the model is switched off (`VERICLAIM_VISION=rules`),
no server answers (2 s check, cached 30 s), the SVG cannot be rendered, or the answer is
outside the vocabulary, SVGs are read by the existing rules and real photos are flagged
`extraction_failed`; the reason is written to the step's trace either way (rule 3).

Deterministic vs probabilistic: picture reading is now probabilistic when a model runs;
everything after the EvidenceStore is unchanged. `make test` (conftest) and `make eval`
(Makefile) pin vision to the rules, so tests and `results/metrics.json` stay identical on a
machine with no model (rule 7). Measured here with the model on: the 4 required cases give
exactly the required decision, route, amount and clauses; the model reads 2 of the 3 demo
drawings correctly (rear view read as "pare-chocs avant", in-vocabulary so not rejected);
the old benchmark rendering cropped the 1200 px drawing to 480 px, which explains its 1/3.
Cost: about 23 s per picture on this CPU the first time, then the response cache.

Jury question: "Your rules read the drawings perfectly; why let a model do it?" Answer:
the rules only read our own synthetic drawings (keywords and one exact red), while a judge's
own photo needs a model. Making the model the default exercises the path real claims would
take, and the closed vocabulary, the fallback and the trace keep it honest. On the
drawings it is less accurate than the rules (2/3 vs 3/3), which is stated in
`docs/limits.md`, and the 4 required results do not change.

## M22b — Pictures: rules first, vision model second

What changed: the order in `agents/image.py`. A drawing the rules can read is answered by
the rules and never reaches the model; only what the rules cannot read -- a real photo
(JPG/PNG) or an SVG without a known zone -- goes to the local vision model, still on by
default when a server answers, still inside the closed vocabulary, still with the reason
in the trace when it is not used or its answer is rejected. Everything else from M22 stays
(sandboxed SVG rendering, `VERICLAIM_VISION=rules`, tests and `make eval` on the rules).

Why: measured in M22, the model reads 2 of the 3 demo drawings, the rules 3 of 3; and
CLAUDE.md asks to prefer deterministic code wherever a rule is enough. With rules first
the model can only add readings where the alternative was "unread". Checked with the
model running: the 4 required cases are exact and instant (no model call), the sample
claim's 3 drawings are all read correctly, a PNG photo is read by the model. Known gap:
for a drawing of a zone outside the vocabulary (a roof) the model still picks one of the 3
zones instead of "inconnue"; its 0.7 confidence is the only signal (docs/limits.md).

Deterministic vs probabilistic: deterministic for every demo file; probabilistic only for
pictures the rules cannot read, which were `extraction_failed` before.

Jury question: "So when does the AI actually look at a picture?" Answer: only when the
rules cannot read it -- a real photo, or a drawing without a zone they know. On our test
claims that never happens, which is why their results are exact and identical everywhere.

## M23 — Demo video, PDF report and file cleanup

What was built: the demo video was re-made from the redesigned portal. Narration, on-screen
text and captions are now correct French with accents (the old unaccented script could be
mispronounced by the voice), the narration matches the screen (the suspicious claim goes
to an expert; the last recorded scene is "Peut-on s'y fier ?"), captions sit on a solid
box so they stay readable over the white portal pages, the page callouts sit above the
highlighted element so captions never hide them, the architecture slide shows the audio
reader, and dead air dropped from up to 7.3 s to at most 3.5 s at scene changes. The PDF
report is rewritten with accents, French table headers, and section 4's heading kept with
its table. The demo pipeline writes straight into `demo/video/public/` (no more committed
copies in `demo/audio`, `demo/captions`, `demo/steps.json`).

Deterministic vs probabilistic: deterministic -- Remotion renders the same video from the
same recordings and narration; only the narration audio comes from an online TTS service
(`edge-tts`), run once and committed.

Jury question: "Is the video the real system or a mock-up?" Answer: the four recorded
scenes are screen captures of the actual exported portal (`demo/record.py` drives a real
browser over `frontend/out/`), with the highlights placed from each element's measured
position; only the title, architecture and results slides are drawn.
