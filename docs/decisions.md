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
