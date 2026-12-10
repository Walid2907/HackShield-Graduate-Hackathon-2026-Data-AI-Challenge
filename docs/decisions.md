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
