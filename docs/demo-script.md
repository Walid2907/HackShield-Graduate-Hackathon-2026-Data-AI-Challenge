# Demo script (< 5 minutes)

Follows the `SUBMISSION.md` format: incoming claim -> specialist outputs -> EvidenceStore +
evidence -> decision/citations/fraud -> degraded case. Every command runs from the
repository root, after `make install`.

A silent guided-tour video with background music follows the same path through the portal
(home -> a claim and its proof -> submitting a claim -> the pipeline -> "Can you trust
it?"): [demo/vericlaim-demo.mp4](../demo/vericlaim-demo.mp4). To rebuild it, see
[demo/video/README.md](../demo/video/README.md). It complements this script for an
asynchronous presentation; the script below stays the reference for the live presentation.

## 0. Before starting (off the clock)

```bash
make install
make test
```

Say: "Everything runs locally, with no API key -- no model call in this mode."

## 1. Normal case -- CLM-SYN-001 (covered collision) -- ~1 min

```bash
make run CLAIM=CLM-SYN-001
```

Show in the JSON output:
- `"decision": "covered"`, `"route": "automatic"`.
- `"citations"`: clauses `C-01`/`C-05` + the exact `evidence_id`s (`ev-form-incident-date`,
  `ev-pdf-estimate-amount`, `ev-image-left-side-damage`) -- every citation points to real
  evidence in the EvidenceStore, never free text.
- `"eligible_amount_eur": 1550.0` -- a 1850 EUR quote minus a 300 EUR deductible (clause C-05).
- The generated letter: `results/letters/CLM-SYN-001.txt`.

Say: "Clause C-05 and the amount both come from a document cited by its id, not from a
hidden calculation."

## 2. Suspicious case -- CLM-SYN-003 (fraud review) -- ~1.5 min

```bash
make run CLAIM=CLM-SYN-003
```

Show:
- `"route": "fraud_review"`, `"fraud_score": 1.0`, `"fraud_signals"`: 3 named signals (quote
  dated before the incident, mismatching amount, vague wording).
- `"citations"` includes `C-04` (contradiction) as well as `C-01`.
- `"explanation"` says explicitly "These signals are not proof of fraud" -- never "fraud
  detected" (CLAUDE.md rule 5).
- `runs/CLM-SYN-003/trace.json`: every step (form, document, image, fraud, consistency,
  clause_lookup, arbiter, letter) with its status and latency.

Say: "The score is a set of explainable signals; the final decision stays `undetermined`,
sent to an expert -- never an automatic accusation."

## 3. Degraded case -- CLM-SYN-002 (missing document) -- ~1 min

```bash
make run CLAIM=CLM-SYN-002
```

Show:
- `"decision": "undetermined"`, `"route": "human_review"`, `"citations": ["C-03", ...]`.
- `"fraud_score": 0.0`, `"fraud_signals": []` -- **a missing document is not a fraud
  signal** (clause C-03, CLAUDE.md rule 5), even though the claim goes to human review.

Say: "A missing document is never treated as a sign of fraud -- it is just an incomplete
claim, routed to a human."

## 4. Core guarantees (if time allows, ~0.5 min) -- invented citation + blind arbiter

```bash
pytest backend/tests/test_arbiter.py::test_arbiter_rejects_a_citation_that_was_never_embedded_in_the_store -q
pytest backend/tests/test_orchestrator.py::test_perturbation_invented_citation_is_rejected_end_to_end -q
pytest backend/tests/test_arbiter.py::test_arbiter_module_imports_no_file_or_io_module -q
```

Say: "An invented citation is rejected explicitly, not silently fixed, and the arbiter
itself imports no file/IO module -- it could not read a raw document even if it wanted to."

## 5. The jury portal (visual alternative to steps 1-3) -- ~2 min

```bash
make api    # terminal 1: local API (submitting a claim)
make web    # terminal 2: http://localhost:3000
```

Show:
- Home page: the 4 claims with their stamp ("Covered", "Expert check", "Incomplete",
  "Not covered").
- Claim 3: the documents sent, the notes taken, then "See the proof" on a reason -- the
  cited note is highlighted in yellow.
- "How it works": the full pipeline in 11 steps, with each step's fallback.
- "Submit a claim" -> "Fill with an example" -> "Analyse the claim": the decision comes back
  through the same chain as the 4 claims.
- "Can you trust it?": expected vs actual, the 3 traps, the limits.

Say: "Everything on screen comes from the real chain; no screen text is hand-written for a
claim, except the one-line 'What to notice'."

## 6. Evaluation (if asked) -- ~0.5 min

```bash
make eval
cat results/report.md
```

Say in one sentence: "These 4 cases are both our demo data and our only test data -- no
separate held-out set, stated in the report's first line rather than presented as
generalisation."

## Expected questions -> where to look

| Question | Short answer | Supporting file |
| --- | --- | --- |
| Deterministic vs probabilistic? | Deterministic wherever a rule is enough; the local vision model only reads pictures the rules cannot read; arbiter and letter by a model only on request. | `docs/decisions.md` (M19, M22b), `docs/limits.md` |
| A new claim? | Through the site ("Submit a claim", `make api`) or a folder in `data/inbox/`; same chain, never in the metrics. | `backend/vericlaim/api.py`, `docs/decisions.md` (M21) |
| How does the arbiter stay blind? | A single argument (`EvidenceStore`), no file/IO import, tested at AST level. | `backend/vericlaim/arbiter.py`, `test_arbiter_module_imports_no_file_or_io_module` |
| An invented citation? | Rejected -> `citation_invalid` -> `human_review`, never silently fixed. | `backend/vericlaim/contract/citations.py`, perturbation `invented_citation` |
| Cases that must go to a human? | Missing document (C-03), contradiction/high fraud risk, low confidence, ambiguous consistency. | `backend/vericlaim/arbiter.py` |
| Measured / not measured? | The 4 cases + 3 perturbations; no held-out set, no precision/recall/F1 at n=4. | `results/report.md`, `docs/limits.md` |
