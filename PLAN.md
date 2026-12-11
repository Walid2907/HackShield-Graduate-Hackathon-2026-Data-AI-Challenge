# Plan — VeriClaim, 2-hour session

Priority tags: **[MUST]** needed for a complete, gradable chain · **[ADV]** architecture
pattern required by the Advanced level (kept even without a UI) · **[CUT-2H]** explicitly
out of scope for this 2-hour session, kept here so we don't lose track of it.
Order follows the grading weights: working chain (25) → multimodal (20) → fraud/decision (15)
→ evaluation (15) → traceability (10) → code/docs (10) → demo (5).

## 2-hour strategy

No FastAPI service, no Next.js portal, no LLM calls, no transformer downloads this session.
Everything is deterministic Python + pytest, driven by `make run` / `make eval` /
`make test`. Reasons:

- The grading grid and EVALUATOR_GUIDE's "code to examine" list never require an API or a
  UI — they ask for the Pydantic schema, the citation validator, the orchestrator, the fraud
  calc, and tests. A CLI that prints the decision JSON satisfies "the launch command".
- `domain` in `contracts/evidence-store.schema.json` only has one enum value (`"auto"`), so
  "classification" is a one-line validation, not a model call. No bart-large-mnli needed.
- Only 5 contract clauses exist (`C-01`..`C-05`) in one markdown file. A deterministic
  per-case-type lookup is 100% accurate here; BM25/dense retrieval adds install time and
  risk for zero accuracy gain on this dataset. Document this as an intentional rule-over-ML
  choice in `docs/decisions.md` (CLAUDE.md explicitly sanctions this).
- No LLM key is required anywhere; nothing in this session depends on GEMINI_API_KEY.
- No VehiDE/CarDD download: the sample SVGs already give us the image modality; the brief
  explicitly allows staying entirely on the repo's synthetic files.

Housekeeping: delete `vericlaim-claude-kit/` — it is an untracked, byte-identical duplicate
of `.claude/`, `CLAUDE.md` and `PLAN.md` at the repo root (verified with `diff`). It adds
nothing and would confuse a grader skimming the repo.

## Milestones (target: ~2h, in order)

- [x] **M0 Scaffold [MUST]** (~5 min) — `backend/vericlaim/` layout, `pyproject.toml` with
  only `pydantic`, `jsonschema`, `pytest` (no fastapi/transformers/litellm yet), Makefile
  (`install`, `test`, `run`, `eval`, `lint` targets — lint can be a no-op if ruff isn't
  installed), `.gitignore` additions (`runs/`, `results/*.json` stay, `data/vehide/*` except
  README). Delete `vericlaim-claude-kit/`. Done when: `make install && make test` pass on an
  empty test.

- [x] **M1 Schemas [MUST]** (~10 min) — Pydantic v2: `Evidence`, `EvidenceStore` (must
  validate against `contracts/evidence-store.schema.json` via the `jsonschema` lib too),
  `Decision` (fields from RESULTS_EXPECTATIONS.md), `AgentResult`, `ErrorState` enum
  (`invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`,
  `needs_human_review`). Done when: `data/sample-claim/expected-evidence-store.json`
  validates with both Pydantic and jsonschema; a bad `evidence_id` pattern is rejected.

- [x] **M2 Ingestion + validation [MUST]** (~10 min) — load `claims.json` + `policies.json`
  (synthetic set) and the single `data/sample-claim/claim.json` folder form; resolve
  attachments; missing/unsupported file → `invalid_input` naming the file. Domain check is a
  one-line assert on the schema's single enum value, not a classifier. Done when: all 4
  synthetic claims + the sample claim load; a claim missing an attachment returns
  `invalid_input`.

- [x] **M3 Specialist agents [MUST]** (~15 min) — each returns `AgentResult`:
  - form agent: incident date/type/description/amount, policy fields
  - document agent: parse `repair-estimate.txt` (amount, date, reference) with simple
    line-based parsing — no pypdf needed yet, txt only
  - image agent: SVG only — zone + severity from title/desc/element ids/red overlay;
    no raster/VLM/YOLO path this session
  Stable ids (`ev-form-incident-date`, `ev-pdf-estimate-amount`, `ev-image-<zone>`),
  `source_ref` = `file#field`. Done when: the sample claim reproduces the evidences in
  `expected-evidence-store.json` (same ids, same facts).

- [x] **M4 Orchestrator [MUST][ADV]** (~15 min) — static async graph in plain code (no LLM
  deciding steps): validate → (form ∥ document ∥ image via `asyncio.gather`) → clause
  lookup ∥ fraud → consistency auditor → blind arbiter → letter. Per-step error states;
  graph always completes (a killed/raising agent yields a routed decision, not a crash).
  Trace per step (status, latency ms) to `runs/<claim_id>/trace.json`. Done when: forcing one
  agent to fail still yields a decision with `needs_human_review`, and the trace names the
  failed step.

- [x] **M5 Clause lookup + citation validator [MUST]** (~10 min) — deterministic mapping from
  case signals to clause ids (collision→C-01, mechanical exclusion→C-02, missing
  evidence→C-03, contradiction→C-04, deductible math→C-05), contract evidences
  (`source_type: contract`, `attributes.clause_id`). Citation validator: (1) id exists in
  EvidenceStore/contract, (2) cited text actually contains the claimed field/value. Done
  when: each of the 4 cases retrieves exactly its required clauses from
  `expected-results.json`; an invented id is rejected with `citation_invalid`.

- [x] **M6 Fraud aggregator [MUST]** (~10 min) — explainable rule-based signals with
  documented weights: estimate date before incident date, declared amount vs estimate
  mismatch, policy effective-date vs incident-date gap, vague/alleged timing keywords.
  Missing documents are explicitly NOT a fraud signal (C-03). Score in [0,1], threshold
  documented. Done when: SYN-003 → high with named signals; SYN-001/004 → low; SYN-002 →
  unknown/not high.

- [x] **M7 Consistency auditor [MUST]** (~10 min) — cross-modal checks (dates, amounts,
  declared type vs coverage) → `consistent | ambiguous | inconsistent` + an issues list
  naming evidence ids. Done when: SYN-003 is `inconsistent` with issues naming the
  conflicting evidence ids.

- [x] **M8 Blind arbiter [MUST][ADV]** (~10 min) — `decide(store: EvidenceStore, policy_view)
  -> Decision`, pure rules (coverage/exclusion/deductible/routing thresholds), no LLM. Runs
  M5's validator on its own output; `citation_invalid` after regeneration attempts →
  `needs_human_review`. Routing: missing key evidence → human_review; contradictions/high
  risk → fraud_review; low confidence → human_review. Done when: a test runs the arbiter in a
  temp dir with every raw file deleted and gets the same decision; a test asserts
  `arbiter.py` imports no file/IO module.

- [x] **M9 Letter writer [MUST]** (~5 min) — French template filled from the `Decision` only
  (no LLM rewrite this session). Neutral "risk signals / requires review" wording, never
  "fraud detected". Done when: letters for the 4 cases land in `results/letters/`.

- [x] **M10 The 4 cases end-to-end [MUST]** (~15 min) — all 4 match CLAUDE.md's table and
  `expected-results.json`; `results/example-decision.json` for SYN-001 in the
  RESULTS_EXPECTATIONS format; pytest for the 4 cases + 3 perturbations (removed attachment,
  shifted date, invented citation). Done when: `make test` green, `make run CLAIM=...` prints
  the right decision for each of the 4.

- [x] **M11 Mini eval bench [MUST]** (~10 min) — `eval/perturb.py` generates the 3
  perturbations above with expected labels (dev set only — **no separate 200-case held-out
  set this session**; say so plainly in `results/report.md` rather than faking rigor).
  Metrics: decision accuracy, invalid-citation rate (must be 0), fraud confusion on the 4
  labeled cases, latency mean. `make eval` writes `results/metrics.json` +
  `results/report.md`.

- [x] **M13 Static review portal + eval dashboard [ADV]** (~20 min) — BRIEF.md's Advanced
  level names "portail de revue et tableau de bord d'evaluation" as part of the target
  architecture (CLAUDE.md: "a human review portal and an evaluation dashboard"). No Next.js
  this session (PLAN.md's own 2-hour strategy already named this exact fallback: "a single
  static HTML page rendering results/report.md is a cheaper substitute than a full app").
  `eval/portal.py` runs the 4 synthetic cases for real and renders one self-contained static
  HTML file (no JS framework, no network assets, no server) with: (1) an eval-dashboard
  section built from `eval/run_eval.py`'s own metrics (accuracy, confusion matrix,
  perturbations, dev-set disclosure carried over verbatim); (2) one review card per claim
  showing decision/route/fraud score+signals, every citation resolved to its actual
  evidence/clause text (not just the id), the trace steps with status (an "error" step
  visibly flagged, not hidden), and the generated letter. `make portal` writes
  `results/portal.html`. Done when: `make portal` succeeds and the file contains, for each
  of the 4 cases, its decision/route and at least one resolved evidence/clause text (not
  just a bare id); a degraded-agent case (reusing the corrupted-SVG perturbation) shows its
  error visibly in the rendered HTML, not silently absent.

- [x] **M14 Next.js frontend [ADV]** (~45 min) — the real review portal + eval dashboard
  from BRIEF.md's Stack section (Next.js + TypeScript + Tailwind in `frontend/`), on top of
  M13's static fallback rather than instead of it. Static export (`output: "export"`, no
  server/API) reading `frontend/src/data/{cases,metrics}.json`, generated by
  `eval/export_frontend_data.py` from the real pipeline (same citation-resolution logic as
  `eval/portal.py`, never a second hand-maintained copy of what a case "really" contains).
  Two routes: `/` (eval dashboard: accuracy, confusion matrix, perturbations) and
  `/claims` + `/claims/[id]` (review portal: decision, fraud signals, citations resolved to
  real text, execution trace with errors visibly flagged, generated letter). Done when:
  `make web-build` succeeds, statically exports all 4 claim pages
  (`/claims/CLM-SYN-00{1..4}`), and `npm run lint` is clean.

- [x] **M15 Short PDF report [MUST]** (~20 min) — BRIEF.md's "Livrables attendus" #5: "une
  courte presentation de l'approche, de l'architecture et des resultats" — the one listed
  deliverable that had no standalone file yet (we had `docs/demo-script.md`, a live-demo
  walkthrough, but no shareable report/presentation document). `docs/build_report.py`
  (`make report`) generates `docs/VeriClaim_Rapport.pdf` with `reportlab` (a one-off
  doc-generation dependency, deliberately not added to `pyproject.toml` — not part of the
  graded pipeline, not covered by `make lint`/`make test`). Pulls real numbers from
  `results/metrics.json` rather than hardcoding them, so the report can't silently drift
  from the actual pipeline output. 2 pages: presentation generale, architecture (the static
  graph, EvidenceStore, blind arbiter, citation validator, the 5 error states), deterministic
  -vs-probabilistic choices, the 4-case results table, eval metrics + confusion matrix +
  perturbations (with the dev-set-only disclosure), known limits. Done when: `make report`
  succeeds and the PDF contains the 4-case table and the dev-set disclosure, verified by
  rendering it to images and reading them.

- [x] **M16 Docs + demo [MUST]** (~10 min) — README quickstart (install, run, demo),
  `docs/decisions.md` (deterministic-over-ML calls made this session and why),
  `docs/limits.md` (no LLM/API/UI/held-out-set yet, named explicitly as next steps, not
  hidden), `docs/demo-script.md` (normal case → suspicious case → degraded case, under 5
  min). Tick what's done in `SUBMISSION.md`. Grep the repo for secrets before the final
  commit.

## Deferred — not attempted this 2-hour session [CUT-2H]

Kept here, not deleted, so the next session knows where to resume (see RESULTS_EXPECTATIONS
"next steps" framing and `docs/limits.md`).

- **LLM layer + `/pick-model`** (LiteLLM client, `config/models.yaml`, Gemini benchmark) —
  no rule gap this needed to close; adds a network/quota dependency for zero point gain today.
- **FastAPI API + SQLite persistence** — not required by the grading anchors; the CLI
  (`make run`, `make eval`) already serves as "the launch command."
- **Next.js review portal + eval dashboard** — same reasoning; if time remains at the end,
  a single static HTML page rendering `results/report.md` is a cheaper substitute than a
  full app.
- **Langfuse observability** — local `trace.json` already satisfies the traceability
  criterion; Langfuse is explicitly optional in ARCHITECTURE.md/BRIEF.md.
- **Audio agent (Whisper, TTS-generated declarations)** — tagged BONUS already; zero audio
  data exists yet, would need generation time we don't have.
- **BM25/dense retrieval, raster image VLM/YOLO path, VehiDE download, gradient-boosting
  fraud model** — no benefit on this 5-clause / SVG-only dataset; revisit only if the team
  continues past this session.

## Open questions
- (add here)
