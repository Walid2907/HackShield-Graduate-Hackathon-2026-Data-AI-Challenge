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

**Update, past the original 2-hour window:** once M0-M11/M13/M16 closed every gap the
grading anchors actually require, the team continued with a real `GEMINI_API_KEY`
available and chose to build the capabilities this section originally deferred: M17 (LLM
enhancement layer, still never required for `make test`/`make eval`/plain `make run` --
every reason above for starting deterministic-only still holds as the *default*, it's no
longer the *ceiling*) and M18 (demo video). M14 (the real Next.js frontend) and M15 (the
PDF report) similarly extend past the original scope. See each milestone's own entry and
`docs/decisions.md` for what changed and why.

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

- [x] **M17 LLM enhancement layer [ADV]** (~60 min) — the team moved past the 2-hour
  deterministic-only scope once a real `GEMINI_API_KEY` was available (see
  `docs/decisions.md`). `backend/vericlaim/llm_client.py`: one shared LiteLLM client
  (per-role model from `config/models.yaml`, `LLM_MODEL_<ROLE>` override, throttling, 429
  **and** transient-503 retry with backoff, on-disk response cache under
  `runs/.llm_cache/`). Three optional roles, each with its own deterministic fallback/
  validator, never the default for `make test`/`make eval`/plain `make run`:
  - **vision** — `agents/image.py`'s raster (.jpg/.png) path, gated on a key, validated
    against the same closed zone/severity vocabulary as the SVG path.
  - **letter** — `letter.py`'s `draft_letter_enhanced`, self-checked by
    `letter_passes_rules` (mentions decision/amount/every cited clause, never a fraud-proof
    phrase) and falls back to the deterministic `draft_letter` if it fails any check.
  - **arbiter** — `arbiter_llm.py`'s `decide_with_llm`, selected only when
    `VERICLAIM_ARBITER=llm` is set, same blindness contract (EvidenceStore only) as
    `arbiter.py`, regenerate-on-citation_invalid up to 2 retries (CLAUDE.md rule 2), falls
    back to the deterministic `decide()` on any failure.
  `eval/model_bench.py` (`/pick-model`, `make model-bench`) discovers every
  generateContent-capable model the key can reach, benchmarks each on the 3 roles against
  the dev set, and writes `results/model-benchmark.json`/`.md`; `config/models.yaml` records
  the per-role choice with the reasoning in `docs/decisions.md`. Tests needing a live call
  are `@pytest.mark.llm`, run via `make test-llm`, never `make test`. Done when: `make test`
  (124 tests) is unaffected and needs no key; `make test-llm` passes with a real key; all 4
  synthetic cases still match CLAUDE.md's table unchanged.

- [x] **M18 Demo video [MUST]** (~90 min) — a 3-minute French demo video following
  `docs/demo-script.md`, "Google product demo" style. `demo/record.py` (Playwright):
  records the frontend's static export, scene by scene (normal/suspicious/degraded/
  dashboard), with a DOM-injected cursor (smooth CSS-transitioned movement, not the OS
  pointer, which Playwright's own video capture never shows), a click ripple, and a
  dim+outline+French-callout highlight per component (2.6-3s pause each); logs every
  highlight's bounding box and scene-relative timestamp to `demo/steps.json`.
  `demo/generate_narration.py` (edge-tts, `fr-FR-YvetteNeural`): one narration track per
  scene plus word-level captions built from edge-tts's own WordBoundary events (not
  estimated), paginated by an explicit `pageBreakAfter` marker every 5 words (gap-based
  auto-pagination doesn't work: fluent TTS speech has near-zero inter-word gaps).
  `demo/video/` (Remotion, scaffolded via the project's own `remotion-create` skill):
  title, an animated architecture diagram, the 4 recordings (zoomed/panned to each
  highlight's bbox from `steps.json`, synced captions, narration), and a results slide
  from `results/metrics.json`. Rendered to `demo/vericlaim-demo.mp4`. Done when: the
  render succeeds, is under 50 MB, `tsc --noEmit` and `eslint` on `demo/video/src` are
  clean, and sampled frames across the full render were visually checked (not just
  individual scene renders).

- [x] **M19 Local models only [ADV]** — the project sheet asks for a local LLM provider
  ("Un fournisseur de modele de langage : model local"), so the Gemini/LiteLLM layer from
  M17 is replaced, not extended: `llm_client.py` now talks stdlib HTTP to an Ollama server
  on loopback only (non-loopback URLs refused), no API key, temperature 0 + fixed seed,
  same on-disk cache; `litellm`/`python-dotenv` removed from the `llm` extra (only `pyyaml`
  left). Roles are opt-in with `VERICLAIM_<ROLE>=llm` alone. `config/models.yaml` holds
  local Ollama tags; `eval/model_bench.py` benchmarks the locally pulled models. Also:
  audio attachments get their own `agents/audio.py` (explicit `extraction_failed`) instead
  of being misrouted to the image agent. Done when: `make test` passes with no model and
  no key, the 4 cases match CLAUDE.md's table, and no Gemini/LiteLLM call remains in code.

- [x] **M19b Local model benchmark + licenses [ADV]** — 5 local models benchmarked with
  their license recorded; only Apache-2.0 / MIT eligible (qwen2.5:3b excluded: Qwen
  Research License, non-commercial). Arbiter `qwen2.5:7b`, vision `qwen2.5vl:3b`, letter
  `phi4-mini`. License texts in `models/licenses/`, table in `models/README.md`;
  `make llm-serve` / `llm-pull` / `llm-licenses`; weights via the `models/ollama` symlink.

- [x] **M20 Judge-friendly portal [ADV]** — the Next.js frontend rewritten for jurors with
  no technical background: the 4 claims as stories with a verdict stamp, each claim page
  in processing order (sent → noted → decided with "Voir la preuve" links → letter), a
  plain-French `/confiance` page (expected vs obtained, trap tests, guarantees, limits).
  All wording in `frontend/src/lib/labels.ts`; no internal code shown untranslated; fraud
  only as "points à vérifier". Done when: `npm run build` exports every page, eslint and
  tsc are clean, and the demo recorder's `data-demo` hooks still resolve.

- [x] **M21 New claims + full pipeline page [ADV]** — any claim folder in `data/inbox/`
  runs through the same graph (`make run CLAIM=<ID>`) and shows up on the site; a local
  stdlib HTTP API (`make api`, 127.0.0.1 only) lets the portal submit a claim ("Déposer un
  dossier") and read its result live; `/fonctionnement` shows the whole pipeline, from the
  three ways a claim arrives to the letter. Inbox claims are git-ignored (may not be
  synthetic) and stay out of the dev-set metrics. Done when: a claim submitted from the
  browser comes back with its decision, a hand-dropped folder gets its own static page,
  and `make test` covers the API (shape checks, unsafe names/ids, loopback-only CORS).

- [x] **M22 Vision model by default [ADV]** — every picture, SVG included, goes to the
  local vision model first (sandboxed SVG → PNG render, closed vocabulary), falling back to
  the rules (SVG) or `extraction_failed` (photos) with the reason in the trace;
  `VERICLAIM_VISION=rules` switches it off; tests and `make eval` pinned to the rules.
  Done when: the 4 required cases match with the model on and with no server, and
  `make test` passes with no model.

- [x] **M22b Pictures: rules first [ADV]** — drawings the rules can read never reach the
  model; real photos and unreadable drawings go to the local vision model (default on,
  closed vocabulary, reason in the trace). Done when: the 4 required cases make no model
  call, the sample claim's 3 drawings are read correctly, a photo is read by the model.

## Deferred — not attempted this session [CUT-2H]

Kept here, not deleted, so the next session knows where to resume (see RESULTS_EXPECTATIONS
"next steps" framing and `docs/limits.md`).

- **SQLite persistence** — not required by the grading anchors; submitted claims are plain
  folders in `data/inbox/` (the API itself landed in M21, stdlib instead of FastAPI).
- **Langfuse observability** — local `trace.json` already satisfies the traceability
  criterion; Langfuse is explicitly optional in ARCHITECTURE.md/BRIEF.md.
- **Audio agent (Whisper, TTS-generated declarations)** — tagged BONUS already; zero audio
  claim data exists yet (the demo video's own narration is a presentation asset, not a
  claim attachment the audio *agent* would ingest).
- **BM25/dense retrieval, YOLO-World image path, VehiDE download, gradient-boosting fraud
  model** — no benefit on this 5-clause / SVG-only dataset; revisit only if the team
  continues past this session. Raster images now have an optional VLM path (M17) instead.

## Open questions
- (add here)
