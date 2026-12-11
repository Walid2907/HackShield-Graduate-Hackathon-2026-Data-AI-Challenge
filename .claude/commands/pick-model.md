---
description: Benchmark the local models pulled into Ollama on our tasks, pick the best per role
---
Goal: choose which local model each LLM role uses, from evidence. Local models only (Ollama
on loopback): no API key, no cloud provider, nothing leaves the machine.

1. Check the local server: `ollama list`. If it isn't running, tell me to run `ollama serve`.
   If no chat model is pulled, suggest the ids in `config/models.yaml` and ask before pulling
   (each is a multi-GB download).
2. Run `make model-bench` (`eval/model_bench.py`). It:
   - lists the models pulled locally (`/api/tags`), skips embedding-only models, and records
     which accept image input (`/api/show` capabilities);
   - runs each candidate through `vericlaim.llm_client.chat` on 3 role tasks, using only the
     synthetic dev cases, never `eval/heldout/`:
     a. **arbiter**: EvidenceStore JSON in → Decision JSON out with mandatory citations
        (score: valid JSON, 0 invented citations via our validator, matches expected
        decision/route);
     b. **vision**: damage zone + severity for a rendered PNG of each sample SVG (score: zone
        and severity match `expected-evidence-store.json`) — only for image-capable models;
     c. **letter**: French letter from a Decision (score: mentions decision, amount, clause
        ids, no fraud accusation — rule checks, no LLM judge);
   - measures per model and role: score, schema errors, regenerations, invented citations,
     mean and p95 latency (cost is 0 EUR, local inference);
   - writes `results/model-benchmark.json` and `results/model-benchmark.md`.
3. Show me the table.
4. Pick per role: highest score with 0 invented citations; ties → lower latency; prefer the
   smaller model when the score gap is under 5 points (it has to run on a laptop CPU).
5. Write the choice to `config/models.yaml` (role → Ollama tag, plus a fallback per role).
   Code reads this file; env var `LLM_MODEL_<ROLE>` overrides it. Offline mode stays the
   default for `make test`; LLM tests are `@pytest.mark.llm` and run with `make test-llm`.
6. Add the benchmark result and the reason for each choice to `docs/decisions.md`. Commit.

Extra instructions: $ARGUMENTS
