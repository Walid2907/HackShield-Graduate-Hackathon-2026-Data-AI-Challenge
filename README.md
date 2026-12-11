# VeriClaim Hackathon

VeriClaim is a prototype for triaging and deciding insurance claims. The system receives a
car insurance claim and produces a traceable decision, a fraud risk score and a draft
settlement letter.

This repository is the teams' starter kit. It contains the brief, the recommended scope,
the interface contracts, a demo claim and the evaluation grid.

## Our prototype: install and run (Advanced level)

This team's implementation: `backend/vericlaim/` (Python package), **Advanced** level of the
brief. Deterministic by default -- `make install`/`make test`/`make eval`/`make run` need no
model and no API key. An optional layer with **local models only** (Ollama on this machine,
no cloud API, no key) exists for three roles (arbiter/vision/letter). For pictures: rules
first, then the local vision model (if it is running, `make llm-serve`) for what the rules
cannot read (real photos, drawings without a known damage area); `VERICLAIM_VISION=rules`
switches it off. The arbiter and the letter are switched on with `VERICLAIM_<ROLE>=llm`.
`make test` and `make eval` read pictures with the rules, for identical results on every
machine -- see `docs/decisions.md` (M17, M19, M22).

```bash
make install   # pip install -e .[dev]; checks that pydantic/jsonschema/pytest import
make test      # pytest -- 181 tests, fully deterministic, never needs a model
make lint      # ruff check backend eval
make run CLAIM=CLM-SYN-001   # runs one claim end to end, prints the Decision as JSON
make eval      # writes results/metrics.json + results/report.md
make portal    # writes results/portal.html -- static review portal + dashboard
make report    # writes docs/VeriClaim_Report.pdf (needs `pip install reportlab`)

# Optional layer, local models (Ollama):
make llm-serve     # local Ollama server (127.0.0.1:11434, CPU), leave it running
make llm-pull      # downloads the models in config/models.yaml + their licenses
                   # (models, licenses and storage: models/README.md)
make install-llm   # installs pyyaml (never required by make install)
VERICLAIM_ARBITER=llm VERICLAIM_LETTER=llm make run CLAIM=CLM-SYN-001
make model-bench   # /pick-model: benchmarks the locally installed models
make test-llm      # pytest -m llm -- real calls to the local model, never in make test
```

`CLAIM` accepts `sample` (the `data/sample-claim/` folder), one of the 4 synthetic cases
(`CLM-SYN-001` to `CLM-SYN-004`, see the table in `CLAUDE.md`) or the id of a claim folder
in `data/inbox/` (see below). Each run prints its decision, writes its letter to
`results/letters/<claim_id>.txt` and its trace to `runs/<claim_id>/trace.json`.

- Minute-by-minute demo script: [docs/demo-script.md](docs/demo-script.md).
- Demo video (silent guided tour with background music): [demo/vericlaim-demo.mp4](demo/vericlaim-demo.mp4) -- to rebuild it, see [demo/video/README.md](demo/video/README.md).
- Limits, cost and latency: [docs/limits.md](docs/limits.md).
- Every technical choice in detail: [docs/decisions.md](docs/decisions.md).
- Short presentation (approach/architecture/results) asked for by the brief:
  [docs/VeriClaim_Report.pdf](docs/VeriClaim_Report.pdf).

The portal (Next.js + TypeScript + Tailwind, see [frontend/README.md](frontend/README.md))
shows the 4 demo claims, the full pipeline, and lets you **submit a new claim**; for that,
the local API must be running:

```bash
cd frontend && npm install   # once
make api         # local API, http://127.0.0.1:8000 (submit a claim, read results)
make web         # npm run dev -- http://localhost:3000 (from the repository root)
make web-build   # npm run build -- static export in frontend/out/
```

A new claim can also be added by hand: a folder `data/inbox/<ID>/` containing `claim.json`
(same shape as `data/sample-claim/claim.json`, or a `policy_id` pointing to
`data/synthetic-dataset/policies.json`) and its documents, then `make run CLAIM=<ID>`. The
site shows it at the next `make web`/`make web-build`. `data/inbox/` is ignored by git.

## Quick start (hackathon brief)

1. Read [BRIEF.md](BRIEF.md), then choose an ambition level.
2. Read the contract [contracts/evidence-store.schema.json](contracts/evidence-store.schema.json).
3. Run the chain on [data/sample-claim](data/sample-claim/) -- see the section above for this
   team's actual commands.
4. Measure the result with [EVALUATION.md](EVALUATION.md).
5. To grade teams, follow [EVALUATOR_GUIDE.md](EVALUATOR_GUIDE.md).
6. Complete [SUBMISSION.md](SUBMISSION.md) before the presentation.
7. For the branch workflow and direct access, follow [COLLABORATION.md](COLLABORATION.md).
8. For the results and metrics to provide, follow [RESULTS_EXPECTATIONS.md](RESULTS_EXPECTATIONS.md).

## What teams are asked to do

Build a prototype that turns a car insurance claim into a usable, verifiable decision.

At minimum, the prototype must:

- receive and validate a claim;
- analyse at least two modalities, for example form + image or form + document;
- produce structured findings in the EvidenceStore;
- look up the relevant policy clauses and cite the evidence used;
- compute a fraud risk score with explainable signals;
- make a decision or route the claim to human review;
- handle at least one missing file, one contradictory piece of information or one invalid output;
- provide a demo, tests and measurements;
- document the technical choices, the limits, the latency and the estimated cost.

Teams can choose the basic, intermediate or advanced level described in
[BRIEF.md](BRIEF.md). They should favour a complete, measured chain over shallow coverage of
every modality.

## Recommended main dataset

The project recommends **VehiDE** for car damage analysis. It contains about 13,945
high-resolution photos and more than 32,000 annotated instances. The dataset page states an
Apache 2.0 license. Reproducible download instructions are in
[data/vehide/README.md](data/vehide/README.md).

The images are not included in GitHub because of their size; each team downloads them
locally.

The synthetic case pack also includes declarations, policies, contract clauses and expected
results to test the full flow: [data/synthetic-dataset/README.md](data/synthetic-dataset/README.md).

## Non-negotiable principles

- Demo data is synthetic: never commit real personal data.
- The arbiter reads only the EvidenceStore, never the raw documents.
- Every decision statement must cite an existing `evidence_id`.
- An invalid output must be rejected explicitly and stay observable.
- Secrets stay in a local `.env` file and are never committed.

## Structure

```text
BRIEF.md                 Brief and objectives
ARCHITECTURE.md          Target architecture and demo flow
DATASETS.md              Allowed data and privacy rules
EVALUATION.md            Measurements and grading grid
SUBMISSION.md            Team submission checklist
EVALUATOR_GUIDE.md       Common grading procedure
contracts/               JSON contracts for the interface between agents
data/sample-claim/       Synthetic demo claim
data/synthetic-dataset/  Synthetic cases, policies and contract
data/vehide/             Instructions for the main image dataset

backend/vericlaim/       This team's implementation (schemas, agents, orchestrator, local
                         API, llm_client.py, arbiter_llm.py -- optional local-model layer)
backend/tests/           pytest tests (4 cases, perturbations, blind arbiter, schemas, API...)
config/                  models.yaml -- model per LLM role (/pick-model)
models/                  Local model licenses and sources (weights live outside the repo)
eval/                    Mini eval bench (make eval), static portal (make portal),
                         frontend data export, model_bench.py (/pick-model)
frontend/                Next.js + TypeScript + Tailwind -- jargon-free portal for the jury:
                         the 4 claims, their evidence, the letter, submitting a claim, the
                         full pipeline and /trust (results, traps, guarantees, limits)
demo/                    record.py (guided tour recorder), make_music.py, video/ (Remotion),
                         vericlaim-demo.mp4
docs/                    decisions.md, limits.md, demo-script.md, VeriClaim_Report.pdf
results/                 example-decision.json, metrics.json, report.md, portal.html,
                         letters/, model-benchmark.json/.md
runs/                    Per-claim execution traces, LLM cache (ignored by git)
```

## Optional services

A local implementation is acceptable. The following services are optional: an LLM
provider, Supabase for persistence and Langfuse for tracing. Teams must document their
choices and the limits of their prototype.

## Data license

Each team must check the license of any external dataset used and state it in its
presentation. The `data/sample-claim` folder is synthetic and provided for the demo only.
