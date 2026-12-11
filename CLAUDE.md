# VeriClaim — Advanced level (HackShield Graduate Hackathon 2026)

## What we are building
A multimodal insurance-claim triage system for auto claims. Input: a claim folder
(form JSON, damage images, repair estimate document, optionally audio). Output: a
traceable decision file (coverage decision, route, fraud risk score with explainable
signals, cited evidence, confidence) and a draft settlement letter.

Target: the **Advanced level** from BRIEF.md — full multimodal chain, parallel
orchestration, an arbiter that is blind to raw files, a human review portal and an
evaluation dashboard.

## Source of truth (read before deciding anything)
- `BRIEF.md`, `ARCHITECTURE.md`, `README.md` — scope and architecture
- `Sinistres_Fraude_VeriClaim_Fiche_Projet_Hackathon 1 1.docx` — full project sheet (agents, stack, models)
- `contracts/evidence-store.schema.json` — the EvidenceStore contract. Our Pydantic models MUST validate against it.
- `RESULTS_EXPECTATIONS.md`, `EVALUATION.md`, `EVALUATOR_GUIDE.md` — what the jury checks and how it scores
- `SUBMISSION.md` — deliverables checklist
- `data/sample-claim/`, `data/synthetic-dataset/` — demo data and the 4 required test cases
- `PLAN.md` — our milestones and progress. Read it at the start of every session.

## Non-negotiable rules (from the subject — breaking one loses points)
1. **The arbiter reads only the EvidenceStore**, never raw files. Enforce it in code:
   the arbiter function takes an `EvidenceStore` object only, its module never imports
   file/IO helpers, and a test runs it with all raw files unavailable.
2. **Every decision statement cites an existing `evidence_id` or clause id.** A validator
   rejects any output citing an unknown id; the output is regenerated (max 2 retries),
   then the claim goes to `needs_human_review` with state `citation_invalid`.
3. **Invalid outputs are rejected explicitly and stay observable** (logged in the trace,
   visible in the portal). Never silently fixed.
4. **The coordinator is code, not an LLM.** Static graph: fixed steps, retries and error
   states decided by code.
5. **A fraud score is never presented as proof.** Wording: "risk signals", "requires
   review". Never "fraud detected". Missing evidence is not a fraud signal (clause C-03).
6. **Synthetic data only.** No real personal data. No secrets in git: `.env` stays local,
   only `.env.example` is committed. Never commit VehiDE/CarDD images.
7. **The system must run with no model and no API key** (deterministic offline mode) so the
   demo and tests are reproducible. Local-model calls (Ollama on loopback) are an optional
   enhancement layer. No cloud LLM API is used anywhere.

## Error states (exact names, from ARCHITECTURE.md)
`invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, `needs_human_review`.
The graph always runs to the end: a failing agent produces an error state, not a crash.

## Required results on the 4 synthetic cases
| Case | Decision | Route | Fraud | Must cite |
|---|---|---|---|---|
| CLM-SYN-001 | covered (1850 − 300 = 1550 EUR) | automatic | low | C-01, C-05 |
| CLM-SYN-002 | undetermined | human_review (missing repair estimate) | unknown | C-03 |
| CLM-SYN-003 | undetermined | fraud_review (contradictions) | high | C-01, C-04 |
| CLM-SYN-004 | not_covered | automatic | low | C-02 |

These 4 are a **dev set**. Final metrics come from a separate held-out set (see PLAN.md M11)
that is never used to tune rules, thresholds or prompts.

## Stack
- Backend: Python 3.10+, Pydantic v2, asyncio, pytest, ruff. Package in `backend/vericlaim/`.
  HTTP API (`api.py`, `make api`): standard library only, 127.0.0.1:8000, no install.
- LLM: local models only, served by Ollama on this machine (project sheet: "model local").
  `backend/vericlaim/llm_client.py` is the one client: stdlib HTTP to a loopback URL
  (`VERICLAIM_OLLAMA_URL`, default `http://127.0.0.1:11434`; non-loopback URLs are refused),
  no API key, temperature 0 + fixed seed, on-disk response cache (model + prompt hash).
  Model per role (arbiter, vision, letter) comes from `config/models.yaml`, chosen by `/pick-model`
  from a benchmark of the locally pulled models — never hardcode a model name elsewhere.
  Only Apache-2.0 / MIT models; their licenses and sources are in `models/README.md` and
  `models/licenses/`. Weights live outside the repo (`models/ollama` symlink, git-ignored);
  start the server with `make llm-serve` (CPU backend, Vulkan off).
  Pictures: rules first, local vision model second (M22b). SVGs the rules can read never
  reach the model; real photos and unreadable SVGs go to the vision model (on by default when
  a server answers, `VERICLAIM_VISION=rules` switches it off), else `extraction_failed`. Arbiter and letter stay opt-in with
  `VERICLAIM_<ROLE>=llm`. `make test` (conftest) and `make eval` pin vision to the rules so
  they are reproducible with no model; LLM tests are `@pytest.mark.llm` (`make test-llm`).
- Retrieval: section-aware clause chunking + `rank_bm25`; dense `BAAI/bge-large-en-v1.5`
  and reranker `BAAI/bge-reranker-v2-m3` are optional (fall back to BM25 if not installed).
- Classification: `facebook/bart-large-mnli` zero-shot, with a keyword fallback.
- Vision: SVG demo images parsed directly (title/desc/element ids/red regions); raster
  images via a local VLM (Ollama) or YOLO-World; evaluated on a small VehiDE subset if downloaded.
- Persistence: SQLite by default (Supabase optional). Tracing: local JSON traces always,
  Langfuse optional.
- Frontend: Next.js + TypeScript + Tailwind in `frontend/` (review portal + eval dashboard).

## Layout
```
backend/vericlaim/
  schemas.py          EvidenceStore, Evidence, Decision, AgentResult, ErrorState
  ingest.py           load + validate claim folder, classify domain
  agents/             form.py, document.py, image.py, audio.py   (specialists)
  contract/           chunker.py, retriever.py, citations.py     (RAG + 3-level validator)
  fraud.py            explainable signals + score
  consistency.py      cross-modal consistency auditor
  arbiter.py          BLIND: EvidenceStore -> Decision
  letter.py           Decision -> draft settlement letter (English)
  orchestrator.py     static async graph, retries, error states, traces
  presenter.py        ClaimOutcome -> portal JSON (shared by the export and the API)
  api.py              local HTTP API: submit a claim (-> data/inbox/), read results
backend/tests/        pytest (4 cases, perturbations, blind-arbiter test, schema tests)
eval/                 perturbation generator, held-out split, metrics runner
results/              example-decision.json, metrics.json, eval report
frontend/             Next.js portal + dashboard
docs/                 decisions.md, limits.md, demo-script.md
```

## Commands (keep these working)
- `make install` — Python deps (and `npm install` in frontend/)
- `make test` — pytest
- `make run CLAIM=CLM-SYN-001` — run one claim end-to-end, print the decision JSON
- `make eval` — run the eval bench, write `results/metrics.json` and `results/report.md`
- `make api` / `make web` — start backend / frontend
- `make lint` — ruff

## How to work
- One milestone from PLAN.md at a time. Read only the files you need.
- After any change: `make lint` and `make test` must pass. Add tests with each feature.
- Commit after each working milestone (`git commit`), on our team branch. Never commit on `main`, never push without me.
- Prefer deterministic code over LLM calls wherever a rule is enough; document why in `docs/decisions.md`.
- If the subject is ambiguous, add the question to PLAN.md "Open questions" and pick the
  most conservative option (route to human review), then tell me.
- After each milestone, add 3–5 lines to `docs/decisions.md`: what was built, which part is
  deterministic vs probabilistic, and one question the jury could ask about it with the answer.
- Everything in English: code, comments, docs, letters, UI text and the demo video (team
  decision, M24). Only the starter kit's synthetic input documents stay in French.
