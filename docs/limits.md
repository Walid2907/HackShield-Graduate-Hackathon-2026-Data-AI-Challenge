# Limits, cost, latency, risks

An honest state of the prototype (see `PLAN.md` for the milestones and
`docs/decisions.md` for the reasoning behind each choice). Nothing below is hidden: every
limit is a documented choice, not an oversight.

## What is not done, and why

- **Local-model layer: never required.** Pictures: rules first; only pictures the rules
  cannot read (real photos, drawings without a known damage area) go to the local vision
  model, if it is running (M22b). `make test` and `make eval` always read pictures with the
  rules. Without `VERICLAIM_ARBITER/LETTER=llm`, everything else is exactly as before: 5
  clauses, a single domain, the fraud/consistency rules, all covered by deterministic code
  (see `docs/decisions.md`, M5/M6). With a local model (Ollama, see `models/README.md`),
  three roles exist -- arbiter, vision, letter -- each with its own deterministic safety
  net and fallback. `eval/model_bench.py` (`/pick-model`, `make model-bench`) and
  `config/models.yaml` are built.
- **Minimal local API, no database.** `make api` starts a standard-library HTTP API (not
  FastAPI: nothing to install), on 127.0.0.1 only, with no authentication: it is made for a
  demo on a single machine, not to be exposed on a network. Submitted claims are plain
  folders in `data/inbox/` (no SQLite/Supabase), ignored by git. Claims submitted from the
  site are not compared with an expected result: they are not part of the metrics.
- **Portal.** Two versions, two uses: `make portal` generates `results/portal.html` (a
  self-contained static page with no dependency, to open a single file without installing
  anything) and `frontend/` is the real Next.js + TypeScript + Tailwind app from BRIEF.md
  (`make web` for development, `make web-build` for the static export -- see
  `docs/decisions.md`, M13 and M14). Both read the same real data (citations already
  resolved to their text, never just an id) and call no LLM. The Next.js app is exported as
  static pages; only "Submit a claim" and the view of a submitted claim call the local API
  (`make api`), and they say clearly how to start it when it is not running.
- **No audio agent.** Marked BONUS from the start; no synthetic audio data exists in the
  repository yet.
- **Pictures: rules first, local vision model second (M22b).**
  `backend/vericlaim/agents/image.py` reads SVG drawings with a hard-coded lexicon of
  damage areas and colours (the 3 demo SVGs: 3 out of 3). Only a picture this lexicon
  cannot read (a real .jpg/.png photo, or an SVG without a known area) goes to the local
  vision model (`qwen2.5vl:3b`), on by default when an Ollama server answers, checked
  against the same closed vocabulary; with no server, or if its answer is rejected, the
  result is `extraction_failed` with the reason in the trace -- never a crash. BM25/dense
  retrieval for the clauses, the reranker and the VehiDE/CarDD download are not done -- no
  accuracy gain is expected on a 5-clause contract and 3 SVGs (see `docs/decisions.md`, M5).
- **No separate held-out set.** The 4 cases in `data/synthetic-dataset` are both the demo
  data and the only test data (dev set). No rule or threshold was tuned against a
  different, unseen set. `results/report.md` says so in its first line rather than
  presenting 100% accuracy as generalisation.
- **No precision/recall/F1 for fraud.** With 4 labelled cases and 3 risk classes, a
  precision/recall figure would be a ratio of small integers that looks more rigorous than
  it is. The confusion matrix in `results/report.md` is the honest version of the same
  information at this scale.
- **No slide deck.** `docs/demo-script.md` gives the 5-8 minute demo script; no separate
  slides were prepared.

## Cost and latency

- **Cost**: zero -- no cloud API, no key. The default mode is local Python; the optional
  layer runs on local models (Ollama, loopback only), so 0 EUR per claim and no data leaves
  the machine. The only cost is CPU/GPU time and the models' disk space (4 models,
  ~11.4 GB: 1.0 to 4.7 GB each, see `models/README.md`). An on-disk cache per prompt avoids
  re-running inference on evaluation reruns.
- **Latency**: measured in `results/metrics.json` (`latency_mean_ms`, around one
  millisecond per claim) and per step in `runs/<claim_id>/trace.json`. It is in-memory,
  deterministic Python with no network call. Measured on this machine (CPU only) when a
  local model is involved: ~23 s per real photo read by the vision model (never for the
  demo drawings, which the rules read), ~15-45 s per call for the arbiter or the letter if
  switched on; the disk cache makes reruns instant.

## Known risks

- **Optional local models are weak on ambiguous cases.** Local benchmark (M19b): the best
  permissively licensed arbiter (`qwen2.5:7b`, Apache-2.0) gets 3 cases out of 4 and answers
  `not_covered` instead of `undetermined` for CLM-SYN-003 (contradictions); its citations
  are valid, so the validator does not reject it. The local vision model can also give a
  valid but wrong area: it reads 2 of the 3 demo drawings (rear view read as "front
  bumper"), and for damage outside the 3 known areas (a roof) it still picks one of them
  instead of "unknown". These errors pass the closed vocabulary; only the lower confidence
  (0.7) tells them apart. Hence the order chosen (M22b): the rules read the drawings
  (3 out of 3), the model is only used for what they cannot read. The arbiter and the
  letter stay opt-in.
- **Model reproducibility per machine.** Temperature 0 + a fixed seed give the same answers
  on the same backend, not across backends (CPU vs Vulkan): the benchmark scores hold for
  `make llm-serve` (CPU).
- **Fixed picture lexicon.** A new damage area or a new SVG outside the `_ZONE_KEYWORDS`
  lexicon will not be recognised by the rules (an explicit error, not a false result) until
  the lexicon is extended.
- **Closed clause set.** `contract/retriever.py` assumes exactly 5 known clauses; a real
  contract would have many more and justify BM25/dense retrieval, already planned as an
  option (`rank_bm25`, `BAAI/bge-*`) but not enabled.
- **Synthetic input documents stay in French.** The starter kit's repair quote and drawings
  are French documents (`Montant total TTC`, `portiere avant gauche`). The system parses
  them as given and writes its notes in English, quoting the original values.
- **A fraud risk is never presented as proof** (CLAUDE.md rule 5): the score stays a set of
  explainable signals, never an accusation -- checked on real output for the 4 cases and by
  the tests (`backend/tests/test_fraud.py`, `backend/tests/test_arbiter.py`).

## Next steps, by expected gain

1. A real held-out set (generate variants of the 4 cases with `eval/perturb.py` as a
   starting point, then create new ones never seen while tuning the rules).
2. Persistence (SQLite) and authentication behind the local API if the portal must serve
   several users; today `data/inbox/` and 127.0.0.1 are enough for the demo.
3. Local-model layer: extend it to clause mapping if the contract grows beyond 5 clauses
   (still unnecessary on the current set, see `docs/decisions.md` M5/M6).
4. Pictures: a wider SVG lexicon; the raster path is already built (local vision model),
   and YOLO-World would remain an option if the volume of real photos justified a
   dedicated detector.
